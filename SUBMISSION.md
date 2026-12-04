# TraceCache

**Category** · Intelligent Contracts

TraceCache is a cache-policy benchmark driven by independently observed Gnosis transactions. A user chooses a finalized block and cache capacity. The contract derives a bounded request stream and computes the minimum possible miss count. Entrants supply policy parameters, and the contract replays them to score hits, misses, and evictions. A strictly better policy replaces the arena leader.

The leader and each validator independently fetch two RPC providers, check finality and every included transaction's position and block binding, then compare the normalized destinations and transaction identities. They recompute the offline cache optimum before accepting the arena. That evidence determines both the baseline and every policy's eventual score.

Tests cover an exhaustive optimum check, competing policies, reuse of the same arena, wrong transaction order, changed destinations, provider disagreement, and nonfinalized blocks. The proof independently solves the live trace and verifies the submitted scores.
