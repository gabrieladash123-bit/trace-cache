# TraceCache

**Category** · Intelligent Contracts

TraceCache is a cache-policy benchmark driven by independently observed Gnosis transactions. A user chooses a finalized block and cache capacity. The contract derives a bounded request stream and computes the minimum possible miss count. Entrants supply policy parameters, and the contract replays them to score hits, misses, and evictions. A strictly better policy replaces the arena leader.

The leader and each validator independently fetch two RPC providers, check finality and every included transaction's position and block binding, then compare the normalized destinations and transaction identities. They recompute the offline cache optimum before accepting the arena. That evidence determines both the baseline and every policy's eventual score.

Tests cover an exhaustive optimum check, competing policies, reuse of the same arena, wrong transaction order, changed destinations, provider disagreement, and nonfinalized blocks. The proof independently solves the live trace and verifies the submitted scores.

The StudioNet demonstration used 37 requests from Gnosis block 49,582,390 and a three-slot cache. The leading score improved from 35 misses to 34, matching the exact offline optimum.

- [Repository](https://github.com/gabrieladash123-bit/trace-cache) · [GenVM checks](https://github.com/gabrieladash123-bit/trace-cache/actions/runs/47273162804)
- [StudioNet contract](https://explorer-studio.genlayer.com/address/0x02EcC0A8E990a6510b0b4B2b5b23FeEDa04561FD) · [Deployment](https://explorer-studio.genlayer.com/tx/0x3c1f65cbea745f9ee37614c04cfc447c3b23cc7bb492029ea56cfedcc831f9d7) · [Arena](https://explorer-studio.genlayer.com/tx/0x2e64d617388bb648901630f380d2836d1a5d337308f535ea61c8be1860afeb50) · [Leaderboard improvement](https://explorer-studio.genlayer.com/tx/0xe41b98a063e82dcec6970b19343984788a4f2c5a416f951e572e1d0ebeca1a8b)
- [Proof journal](https://github.com/gabrieladash123-bit/trace-cache/blob/main/proofs/studionet.json) · [Hosted verification](https://github.com/gabrieladash123-bit/trace-cache/actions/runs/47273999680)
