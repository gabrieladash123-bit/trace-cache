# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

import hashlib
import json
import re
from collections import Counter

from genlayer import *


PROVIDERS = ("https://rpc.gnosis.gateway.fm", "https://gnosis.drpc.org")
TRACE_LIMIT = 48
MIN_REQUESTS = 16


def _json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _quantity(value) -> int:
    if not isinstance(value, str) or re.fullmatch(r"0x(?:0|[1-9a-f][0-9a-f]{0,15})", value) is None:
        raise ValueError("Invalid RPC quantity")
    return int(value, 16)


def _hex(value, digits: int) -> str:
    if not isinstance(value, str) or len(value) != digits + 2 or re.fullmatch(r"0x[0-9A-Fa-f]+", value) is None:
        raise ValueError("Invalid RPC hex data")
    return value.lower()


def _block(url: str, height: int) -> dict:
    calls = [
        {"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []},
        {"jsonrpc": "2.0", "id": 2, "method": "eth_getBlockByNumber", "params": ["finalized", False]},
        {"jsonrpc": "2.0", "id": 3, "method": "eth_getBlockByNumber", "params": [hex(height), True]},
    ]
    response = gl.nondet.web.request(url, method="POST", body=_json(calls).encode("ascii"),
                                     headers={"Content-Type": "application/json"})
    if response.status != 200 or len(response.body) > 900_000:
        raise gl.vm.UserError("Gnosis RPC unavailable or block body too large")
    try:
        results = json.loads(response.body.decode("utf-8"))
        if not isinstance(results, list) or len(results) != 3:
            raise ValueError("Missing RPC responses")
        rows = {}
        for row in results:
            key = row["id"]
            if type(key) is not int or key not in (1, 2, 3) or key in rows or row.get("jsonrpc") != "2.0" or "error" in row:
                raise ValueError("Invalid RPC envelope")
            rows[key] = row["result"]
        if _quantity(rows[1]) != 100:
            raise ValueError("Wrong chain")
        if _quantity(rows[2]["number"]) < height:
            raise gl.vm.UserError("Target block is not finalized")
        block = rows[3]
        block_hash = _hex(block["hash"], 64)
        transactions = block["transactions"]
        if _quantity(block["number"]) != height or not isinstance(transactions, list) or len(transactions) < MIN_REQUESTS:
            raise ValueError("Wrong block or insufficient requests")
        labels, indexes, trace, hashes = [], {}, [], []
        seen = set()
        for position, tx in enumerate(transactions[:TRACE_LIMIT]):
            tx_hash = _hex(tx["hash"], 64)
            if (tx_hash in seen or _quantity(tx["transactionIndex"]) != position or _quantity(tx["blockNumber"]) != height
                    or _hex(tx["blockHash"], 64) != block_hash):
                raise ValueError("Invalid transaction order or membership")
            seen.add(tx_hash)
            address = tx["to"]
            label = "create:" + tx_hash if address is None else _hex(address, 40)
            if label not in indexes:
                indexes[label] = len(labels)
                labels.append(label)
            trace.append(indexes[label])
            hashes.append(tx_hash)
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        raise gl.vm.UserError("Invalid Gnosis trace evidence")
    return {"height": height, "block_hash": block_hash, "labels": labels, "trace": trace, "transaction_hashes": hashes,
            "block_transactions": len(transactions)}


def _optimal(trace: list[int], capacity: int) -> int:
    # At a full miss, evict the cached item whose next request is farthest away.
    next_uses = [len(trace)] * len(trace)
    future = {}
    for position in range(len(trace) - 1, -1, -1):
        request = trace[position]
        next_uses[position] = future.get(request, len(trace))
        future[request] = position
    resident = {}
    misses = 0
    for position, request in enumerate(trace):
        if request not in resident:
            misses += 1
            if len(resident) == capacity:
                victim = max(resident, key=lambda label: (resident[label], -label))
                del resident[victim]
        resident[request] = next_uses[position]
    return misses


def _simulate(arena: dict, recency: int, frequency: int, lookback: int) -> dict:
    trace, capacity = arena["trace"], arena["capacity"]
    resident, evictions = {}, []
    misses = 0
    for position, request in enumerate(trace):
        if request not in resident:
            misses += 1
            if len(resident) == capacity:
                counts = Counter(trace[max(0, position - lookback):position])
                victim = max(resident, key=lambda label: (recency * (position - resident[label]) - frequency * counts[label], -label))
                evictions.append([position, victim, request])
                del resident[victim]
        resident[request] = position
    return {"policy": [recency, frequency, lookback], "misses": misses, "hits": len(trace) - misses,
            "excess_misses": misses - arena["optimal_misses"], "evictions": evictions}


class TraceCache(gl.Contract):
    arenas: TreeMap[str, str]
    leaders: TreeMap[str, str]

    def __init__(self):
        pass

    @gl.public.write
    def open_arena(self, height: u32, capacity: u32) -> dict:
        if height == 0 or not 1 <= capacity <= 8:
            raise gl.vm.UserError("Expected a positive block height and capacity from 1 through 8")

        def observe():
            first, second = (_block(provider, height) for provider in PROVIDERS)
            if first != second:
                raise gl.vm.UserError("Gnosis providers disagree on transaction trace")
            trace = first["trace"]
            if len(first["labels"]) <= capacity or len(first["labels"]) == len(trace):
                raise gl.vm.UserError("Trace must have repeated requests and more keys than cache slots")
            return _json({**first, "capacity": capacity, "providers": list(PROVIDERS), "optimal_misses": _optimal(trace, capacity)})

        def validate(leader):
            if not isinstance(leader, gl.vm.Return):
                return False
            try:
                return observe() == leader.calldata
            except gl.vm.UserError:
                return False

        agreement = gl.vm.run_nondet_unsafe(observe, validate)
        arena = json.loads(agreement)
        key = hashlib.sha256(agreement.encode("ascii")).hexdigest()
        arena["id"] = key
        if key not in self.arenas:
            self.arenas[key] = _json(arena)
        return arena

    @gl.public.view
    def get_arena(self, key: str) -> dict | None:
        return json.loads(self.arenas[key]) if len(key) == 64 and key in self.arenas else None

    @gl.public.view
    def leader(self, key: str) -> dict | None:
        return json.loads(self.leaders[key]) if len(key) == 64 and key in self.leaders else None

    @gl.public.view
    def preview(self, key: str, recency: u32, frequency: u32, lookback: u32) -> dict | None:
        arena = self.get_arena(key)
        if arena is None or recency > 32 or frequency > 32 or recency + frequency == 0 or not 1 <= lookback <= TRACE_LIMIT:
            return None
        return _simulate(arena, recency, frequency, lookback)

    @gl.public.write
    def submit(self, key: str, recency: u32, frequency: u32, lookback: u32) -> dict:
        score = self.preview(key, recency, frequency, lookback)
        if score is None:
            raise gl.vm.UserError("Unknown arena or invalid policy parameters")
        candidate = {"entrant": str(gl.message.sender_address).lower(), **score}
        lead = self.leader(key)
        improved = lead is None or score["misses"] < lead["misses"]
        if improved:
            self.leaders[key] = _json(candidate)
        return {"improved": improved, "candidate": candidate, "leader": candidate if improved else lead}
