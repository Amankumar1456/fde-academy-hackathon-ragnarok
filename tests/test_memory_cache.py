"""Memory and volatility-aware cache. No network and no model calls: run with  python -m pytest tests -q"""
import os
import sys
import tempfile

TMP = tempfile.mkdtemp()
os.environ.update(MEMORY_DB=os.path.join(TMP, "m.db"), LLM_CACHE_DIR=os.path.join(TMP, "cache"),
                  UPSTASH_REDIS_REST_URL="", SUPABASE_URL="", LLM_MOCK="1", EMBED="off")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import llm  # noqa: E402
import router  # noqa: E402
import store  # noqa: E402

A = {"id": "CU-12225", "role": "customer"}
B = {"id": "CU-10625", "role": "customer"}
EXEC = {"id": "ST-003", "role": "claims_executive"}


def test_follow_up_uses_conversation_memory_and_fresh_values():
    first = router.handle("What is the status of my claim CL-26-0001847?", A, "t-conv-1")
    assert first["value"] == "surveyed"
    follow = router.handle("And how much will it pay once it is approved?", A, "t-conv-1")
    assert follow["value"] == 19940  # computed again from the database, not replayed
    live_turns = store.MEMORY.recent(A, "t-conv-1")
    assert all(t["answer"] is None for t in live_turns if t["volatile"])  # live answers are never stored


def test_memory_is_isolated_per_user_and_role():
    router.handle("What is the status of my claim CL-26-0001847?", A, "t-conv-2")
    other = router.handle("And how much will it pay?", B, "t-conv-2")  # same conversation id, different user
    assert "CL-26-0001847" not in other["answer"]
    assert store.MEMORY.recent(B, "t-conv-2")[0]["claim_no"] is None
    assert all(t["question"] for t in store.MEMORY.recent(EXEC))  # nothing of A's leaks into another role


def test_history_lists_own_questions_only():
    router.handle("What is the status of my claim CL-26-0001847?", A, None)
    h = router.handle("What did I ask before?", A, None)
    assert "CL-26-0001847" in h["answer"]
    assert "ask again for the current figures" in h["answer"]
    assert "CL-26-0001847" not in router.handle("What did I ask before?", B, None)["answer"]


def test_cache_hit_requires_identical_live_values(monkeypatch):
    monkeypatch.delenv("LLM_MOCK", raising=False)
    calls = []
    monkeypatch.setattr(llm, "MODELS", [("http://x", "fake", "NONE")])
    monkeypatch.setattr(llm, "_call", lambda *a, **k: calls.append(a[4]) or f"answer {len(calls)}")
    assert llm.chat("s", "q", live={"claim.status": "surveyed"}) == "answer 1"
    assert llm.chat("s", "q", live={"claim.status": "surveyed"}) == "answer 1"   # same live values: cache hit
    assert llm.chat("s", "q", live={"claim.status": "approved"}) == "answer 2"   # status changed: asked again
    assert "approved" in calls[-1] and len(calls) == 2
    entry = store.CACHE.get(llm.cache_key("s", "q", False))
    assert entry["live_fields"] == ["claim.status"]


def test_audit_record_has_no_personal_data_and_budget_is_respected(monkeypatch):
    import telemetry
    r = telemetry.start({"id": "CU-12225", "role": "customer"})
    out = router.handle("What is the phone number on my claim CL-26-0001847?", A, None)
    rec = telemetry.finish(r, "What is the phone number on my claim CL-26-0001847?", dict(out), out.pop("_route", "x"))
    line = str(rec)
    assert "CL-26-0001847" not in line and "CU-12225" not in line and "phone" not in line
    assert rec["llm_calls"] == 0 and rec["route"]
    # budget exhausted: no model call is started at all
    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.setattr(llm, "MODELS", [("http://x", "fake", "NONE")])
    monkeypatch.setattr(llm, "_call", lambda *a, **k: (_ for _ in ()).throw(AssertionError("called")))
    r2 = telemetry.start(A)
    r2.deadline = r2.start  # no time left
    assert llm.chat("s", "budget-test", live=None) is None


def test_rate_limit_review_queue_and_versions(monkeypatch):
    import telemetry
    monkeypatch.setattr(telemetry, "RATE_PER_USER", 3)
    telemetry._hits.clear()
    assert [telemetry.allow("CU-RATE")[0] for _ in range(4)] == [True, True, True, False]
    assert telemetry.allow("CU-OTHER")[0]  # the limit is per user
    r = telemetry.start(EXEC)
    out = router.handle("Summarise the surveyor's remarks on claim CL-26-0001001.", EXEC, None)
    rec = telemetry.finish(r, "Summarise the surveyor's remarks on claim CL-26-0001001.", dict(out), out.pop("_route", "x"))
    assert rec["queued_for_review"] and rec["code_version"] and rec["data_version"]
    item = telemetry.review_items(1)[0]
    assert "planted instruction in the record" in item["reasons"]
