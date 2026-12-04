# TraceCache

**Benchmark cache policies against the exact offline optimum on a verified transaction trace.**

[![GenVM checks](https://github.com/gabrieladash123-bit/trace-cache/actions/workflows/checks.yml/badge.svg)](https://github.com/gabrieladash123-bit/trace-cache/actions/workflows/checks.yml)
[Contract](contracts/trace_cache.py) · [Direct tests](tests/direct) · [Submission](SUBMISSION.md)

[StudioNet contract](https://explorer-studio.genlayer.com/address/0x02EcC0A8E990a6510b0b4B2b5b23FeEDa04561FD) · [Proof journal](proofs/studionet.json) · [Hosted verification](https://github.com/gabrieladash123-bit/trace-cache/actions/runs/47273999680)

TraceCache gives policy authors a shared, reproducible cache workload. The contract derives requests from up to the first 48 transactions of a finalized Gnosis block and calculates the smallest achievable miss count for the chosen capacity. It executes every submitted policy itself and stores the first policy to achieve each strict improvement.

```mermaid
flowchart LR
    G[Two Gnosis RPC providers] --> L[Leader derives the ordered trace]
    G --> V[Validators independently derive the trace]
    L --> E{Exact trace and offline bound agreement}
    V --> E
    E --> T[Open benchmark arena]
    P[Policy parameters] --> R[Replay policy on the agreed trace]
    T --> R
    R --> S[Update leader on a strict improvement]
```

## Evidence

Inside the nondeterministic block, every node queries two public RPCs for chain ID, finalized height, and the target block with transaction details. Each checks the transaction positions, transaction hashes, and block membership. Calls to the same destination produce the same request key. Each contract creation produces its own key keyed by the transaction hash. The providers must agree on the normalized prefix. Validators then calculate the exact offline optimum and compare the full result with the leader. [Gnosis RPC documentation](https://docs.gnosis.io/about/networks/mainnet) · [GenLayer equivalence](https://docs.genlayer.com/developers/intelligent-contracts/equivalence-principle)

The request stream uses top-level transaction destinations as synthetic cache keys. Every arena starts with an empty cache, equal-size keys, compulsory admission on a miss, and a capacity of 1–8. An arena needs at least 16 transactions, repeated requests, and more distinct keys than available cache slots.

## Scoring

The offline reference evicts the resident key whose next request is farthest away. For the arena's cache model this gives the minimum possible number of misses. The replay checks that optimum by exploring the cache states reachable at each position and minimizing over each legal eviction. [Farthest-in-future optimality](https://www.cs.princeton.edu/~wayne/kleinberg-tardos/pdf/04GreedyAlgorithmsI.pdf#page=40)

An entrant supplies `recency`, `frequency`, and `lookback`. On a full-cache miss, the policy evicts the resident key with the largest `recency × age − frequency × recent_references`. `age` is the number of requests since its last use. `recent_references` counts prior requests within the lookback window. The first-seen key index breaks ties in ascending order. Both weights are integers from 0 through 32, at least one is positive, and lookback is 1–48.

| Method | Result |
| --- | --- |
| `open_arena(height, capacity)` | Observe the finalized trace and open its content-addressed arena. |
| `get_arena(id)` | Read the trace, transaction hashes, and exact offline minimum. |
| `preview(id, recency, frequency, lookback)` | Return hits, misses, excess misses, and every eviction. |
| `submit(id, recency, frequency, lookback)` | Replay the parameters and update the leader if misses decrease. |
| `leader(id)` | Read the current leading policy and its replay. |

Opening the same arena again preserves its leader. Equally scoring policies leave the earlier record in place. The published results describe the selected historical workload and policy family.

## StudioNet proof

Gnosis block 49,582,390 provided 37 requests for 34 distinct items. With a three-slot cache, the independent exhaustive solver found an optimum of 34 misses. Two wallets submitted policies, and the second took the lead. [Gnosis block](https://gnosisscan.io/block/49582390)

| Policy `[recency, frequency, lookback]` | Hits | Misses | Excess misses |
| --- | ---: | ---: | ---: |
| `[0, 1, 48]` | 2 | 35 | 1 |
| `[1, 0, 48]` | 3 | 34 | 0 |

| Transaction | Agree votes |
| --- | ---: |
| [Deployment](https://explorer-studio.genlayer.com/tx/0x3c1f65cbea745f9ee37614c04cfc447c3b23cc7bb492029ea56cfedcc831f9d7) | 4/5 |
| [Open finalized trace](https://explorer-studio.genlayer.com/tx/0x2e64d617388bb648901630f380d2836d1a5d337308f535ea61c8be1860afeb50) | 3/5 |
| [Submit baseline policy](https://explorer-studio.genlayer.com/tx/0x91ca3c10034158d990d377d8370c0a662b903aebc4564ddd44f515d1ed3a4791) | 4/5 |
| [Submit improved policy](https://explorer-studio.genlayer.com/tx/0xe41b98a063e82dcec6970b19343984788a4f2c5a416f951e572e1d0ebeca1a8b) | 4/5 |

## Checks

```sh
python -m pip install -r requirements-dev.txt
genvm-lint download --version v0.2.16
genvm-lint check contracts/trace_cache.py
python -m pytest tests/direct -q
npm ci
npm run preflight
npm run verify
```
