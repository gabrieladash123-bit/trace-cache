import assert from "node:assert/strict";
import { createHash } from "node:crypto";

export const providers = ["https://rpc.gnosis.gateway.fm", "https://gnosis.drpc.org"];
const heights = [49_582_389, 49_582_390, 49_582_400, 49_582_500, 49_583_000, 49_584_000, 49_585_000, 49_590_000];
const policies = [[1, 0, 48], [0, 1, 1], [0, 1, 48], [1, 32, 8], [1, 8, 24], [2, 3, 48]];

export function canonical(value) {
  if (typeof value === "bigint") return Number(value);
  if (Array.isArray(value)) return value.map(canonical);
  if (value instanceof Map) return canonical(Object.fromEntries(value));
  if (value !== null && typeof value === "object") {
    return Object.fromEntries(Object.keys(value).sort().map(key => [key, canonical(value[key])]));
  }
  return value;
}

export function sha(value) {
  return createHash("sha256").update(value).digest("hex");
}

async function block(provider, height) {
  const target = `0x${height.toString(16)}`;
  const calls = [
    { jsonrpc: "2.0", id: 1, method: "eth_chainId", params: [] },
    { jsonrpc: "2.0", id: 2, method: "eth_getBlockByNumber", params: ["finalized", false] },
    { jsonrpc: "2.0", id: 3, method: "eth_getBlockByNumber", params: [target, true] },
  ];
  const response = await fetch(provider, { method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify(calls), signal: AbortSignal.timeout(22_000) });
  assert(response.ok, `Gnosis RPC HTTP ${response.status} at ${provider}`);
  const raw = await response.text();
  assert(raw.length <= 900_000);
  const items = JSON.parse(raw);
  assert.equal(items.length, 3);
  assert(items.every(item => item.jsonrpc === "2.0" && !item.error));
  const data = new Map(items.map(({ id, result }) => [id, result]));
  assert.equal(Number(data.get(1)), 100);
  assert(Number(data.get(2).number) >= height);
  const found = data.get(3);
  assert.equal(found.number, target);
  assert.match(found.hash, /^0x[0-9a-f]{64}$/i);
  const block_hash = found.hash.toLowerCase();
  const labels = [];
  const transaction_hashes = [];
  const trace = found.transactions.slice(0, 48).map((tx, position) => {
    assert.equal(Number(tx.transactionIndex), position);
    assert.equal(tx.blockNumber, target);
    assert.equal(tx.blockHash.toLowerCase(), block_hash);
    assert.match(tx.hash, /^0x[0-9a-f]{64}$/i);
    const hash = tx.hash.toLowerCase();
    assert(!transaction_hashes.includes(hash));
    transaction_hashes.push(hash);
    if (tx.to !== null) assert.match(tx.to, /^0x[0-9a-f]{40}$/i);
    const label = tx.to === null ? `create:${hash}` : tx.to.toLowerCase();
    if (!labels.includes(label)) labels.push(label);
    return labels.indexOf(label);
  });
  return { height, block_hash, trace, labels, transaction_hashes, block_transactions: found.transactions.length };
}

async function observed(height) {
  const [one, two] = await Promise.all(providers.map(provider => block(provider, height)));
  assert.deepEqual(one, two);
  return one;
}

export function exhaustive(trace, capacity) {
  const memo = new Map();
  function cost(position, cache) {
    if (position === trace.length) return 0;
    const key = `${position}:${cache.join(",")}`;
    if (memo.has(key)) return memo.get(key);
    const item = trace[position];
    let misses;
    if (cache.includes(item)) misses = cost(position + 1, cache);
    else if (cache.length < capacity) misses = 1 + cost(position + 1, [...cache, item].sort((a, b) => a - b));
    else misses = 1 + Math.min(...cache.map(victim => cost(position + 1, [...cache.filter(value => value !== victim), item].sort((a, b) => a - b))));
    memo.set(key, misses);
    return misses;
  }
  return cost(0, []);
}

export function score(arena, policy) {
  const [recency, frequency, lookback] = policy;
  const seen = [];
  const resident = new Set();
  const evictions = [];
  let misses = 0;
  for (const item of arena.trace) {
    if (!resident.has(item)) {
      misses++;
      if (resident.size === arena.capacity) {
        const window = seen.slice(-lookback);
        const value = label => recency * (seen.length - seen.lastIndexOf(label)) - frequency * window.filter(item => item === label).length;
        const victim = [...resident].sort((a, b) => value(b) - value(a) || a - b)[0];
        resident.delete(victim);
        evictions.push([seen.length, victim, item]);
      }
      resident.add(item);
    }
    seen.push(item);
  }
  return canonical({ policy, misses, hits: seen.length - misses, excess_misses: misses - arena.optimal_misses, evictions });
}

function arrange(records, capacity) {
  const profile = canonical({ ...records, capacity, providers, optimal_misses: exhaustive(records.trace, capacity) });
  return canonical({ ...profile, id: sha(JSON.stringify(profile)) });
}

function entrants(arena) {
  const ballot = policies.map(policy => score(arena, policy));
  const poor = ballot.reduce((left, right) => left.misses >= right.misses ? left : right);
  const better = ballot.reduce((left, right) => left.misses <= right.misses ? left : right);
  return { poor, better };
}

export async function demo(prior) {
  if (prior) {
    const arena = arrange(await observed(prior.height), prior.capacity);
    return { arena, ...entrants(arena) };
  }
  for (const height of heights) {
    const data = await observed(height);
    if (data.trace.length < 16 || data.labels.length === data.trace.length) continue;
    for (const capacity of [3, 2, 4]) {
      if (data.labels.length <= capacity) continue;
      const provisional = { ...data, capacity, optimal_misses: 0 };
      const { poor, better } = entrants(provisional);
      if (poor.misses <= better.misses) continue;
      const arena = arrange(data, capacity);
      return { arena, ...entrants(arena) };
    }
  }
  throw new Error("No demonstration block had two differently scoring policies");
}
