import functools
import json
import re

import pytest


HEIGHT = 49_582_389
BLOCK = "0x" + "ab" * 32
PROVIDERS = ["https://rpc.gnosis.gateway.fm", "https://gnosis.drpc.org"]
TRACE = [0, 1, 0, 2, 0, 3, 0, 1, 2, 0, 1, 3, 2, 0, 1, 0]
LRU = (1, 0, 48)
LFU = (0, 1, 48)


@pytest.fixture
def contract(direct_deploy):
    return direct_deploy("contracts/trace_cache.py", sdk_version="v0.2.16")


def response(trace=TRACE, *, chain=100, finalized=HEIGHT + 20):
    txs = [{"transactionIndex": hex(index), "blockNumber": hex(HEIGHT), "blockHash": BLOCK,
            "hash": f"0x{index + 1:064x}", "to": None if label is None else f"0x{label + 1:040x}"}
           for index, label in enumerate(trace)]
    block = {"number": hex(HEIGHT), "hash": BLOCK, "transactions": txs}
    return [{"id": index, "jsonrpc": "2.0", "result": value}
            for index, value in enumerate([hex(chain), {"number": hex(finalized)}, block], start=1)]


def provide(vm, first=None, second=None):
    vm.clear_mocks()
    first = first if first is not None else response()
    second = second if second is not None else first
    for provider, payload in zip(PROVIDERS, [first, second], strict=True):
        vm.mock_web(re.escape(provider), {"method": "POST", "response": {
            "status": 200, "headers": {"content-type": "application/json"}, "body": json.dumps(payload).encode(),
        }})


def exhaustive(trace, capacity):
    @functools.lru_cache(None)
    def cost(position, cache):
        if position == len(trace):
            return 0
        item = trace[position]
        if item in cache:
            return cost(position + 1, cache)
        if len(cache) < capacity:
            return 1 + cost(position + 1, cache | {item})
        return 1 + min(cost(position + 1, (cache - {victim}) | {item}) for victim in cache)

    return cost(0, frozenset())


def test_offline_reference_matches_exhaustive_eviction(direct_vm, contract):
    provide(direct_vm, response(), list(reversed(response(finalized=HEIGHT + 999))))
    for capacity in (1, 2, 3):
        arena = contract.open_arena(HEIGHT, capacity)
        assert direct_vm.run_validator() is True
        assert arena["optimal_misses"] == exhaustive(arena["trace"], capacity)
        assert contract.get_arena(arena["id"]) == arena


def test_leaderboard_replays_policies_and_requires_improvement(direct_vm, contract, direct_alice, direct_bob):
    provide(direct_vm)
    arena = contract.open_arena(HEIGHT, 2)
    key = arena["id"]
    assert contract.leader(key) is None
    lru, lfu = (contract.preview(key, *policy) for policy in (LRU, LFU))
    assert (lru["misses"], lru["excess_misses"], lfu["misses"], lfu["excess_misses"]) == (12, 2, 10, 0)
    with direct_vm.prank(direct_alice):
        poor = contract.submit(key, *LRU)
    with direct_vm.prank(direct_bob):
        best = contract.submit(key, *LFU)
        tied = contract.submit(key, *LFU)
    with direct_vm.prank(direct_alice):
        worse = contract.submit(key, *LRU)
    assert poor["improved"] and best["improved"] and not tied["improved"] and not worse["improved"]
    assert best["candidate"]["entrant"] != poor["candidate"]["entrant"]
    assert best["leader"] == {**lfu, "entrant": best["candidate"]["entrant"]}
    assert contract.open_arena(HEIGHT, 2)["id"] == key
    assert contract.leader(key) == best["leader"] == worse["leader"] == tied["leader"]


def test_benchmark_binds_order_and_transactions(direct_vm, contract):
    provide(direct_vm)
    original = contract.open_arena(HEIGHT, 2)
    swapped = TRACE.copy()
    swapped[1], swapped[3] = swapped[3], swapped[1]
    provide(direct_vm, response(swapped))
    assert direct_vm.run_validator() is False
    changed = contract.open_arena(HEIGHT, 2)
    assert changed["id"] != original["id"] and changed["transaction_hashes"] == original["transaction_hashes"]


def test_creation_is_a_distinct_request_and_invalid_policy_fails(direct_vm, contract):
    trace = [None, None, *TRACE[2:]]
    provide(direct_vm, response(trace))
    arena = contract.open_arena(HEIGHT, 2)
    assert arena["labels"][0] == "create:0x" + "0" * 63 + "1"
    assert arena["labels"][1] == "create:0x" + "0" * 63 + "2"
    for bad in ((0, 0, 48), (33, 1, 8), (1, 1, 49), (1, 1, 0)):
        assert contract.preview(arena["id"], *bad) is None
    with direct_vm.expect_revert("Unknown arena or invalid policy parameters"):
        contract.submit(arena["id"], 0, 0, 1)


@pytest.mark.parametrize("fault,error", [
    ("chain", "Invalid Gnosis trace evidence"), ("height", "Target block is not finalized"),
    ("order", "Invalid Gnosis trace evidence"), ("duplicate", "Invalid Gnosis trace evidence"),
    ("disagreement", "Gnosis providers disagree on transaction trace"),
    ("no reuse", "Trace must have repeated requests and more keys than cache slots"),
])
def test_bad_evidence_fails_closed(direct_vm, contract, fault, error):
    first, second = response(), response()
    if fault == "chain":
        second = response(chain=1)
    elif fault == "height":
        second = response(finalized=HEIGHT - 1)
    elif fault == "order":
        second[2]["result"]["transactions"][0]["transactionIndex"] = "0x1"
    elif fault == "duplicate":
        txs = second[2]["result"]["transactions"]
        txs[1]["hash"] = txs[0]["hash"]
    elif fault == "disagreement":
        second[2]["result"]["transactions"][0]["to"] = "0x" + "ef" * 20
    elif fault == "no reuse":
        first = second = response(list(range(16)))
    provide(direct_vm, first, second)
    with direct_vm.expect_revert(error):
        contract.open_arena(HEIGHT, 2)
