"""JalanJalanMY AI service V2 (Topic 7): retrieval-augmented generation on top of the unchanged V1 service.

V2 flow:  question → V1 input_check (stop before retrieval if REFUSE/REVIEW)
                   → retriever (authorised corpus-v2 records, state filter, relevance gate)
                   → evidence string of [record_id] chunks
                   → V1 run_service (same promoted prompt, contract, guardrails, model)
V1 stays callable as src.ai_service.integrated_service(payload) for comparison.
"""
from __future__ import annotations

import re
import time
from typing import Optional

import src.ai_service as V1
from src.retriever import RAG_CFG, ROOT, Retriever, build_evidence, load_corpus

SERVICE_VERSION_V2 = "ai-service-2.1.0"
MSG_NO_EVIDENCE = ("This is not stated in the official guides I have, so I can't give a verified answer. "
                   "Please check the official tourism source.")
MSG_RETRIEVAL_DOWN = "I can't search the official guides right now. Please try again later or check the official tourism source."

_RETRIEVER: Optional[Retriever] = None

# V2-OUT-07 (added in 2.1.0 after run 1): a time rule such as "at least 2 hours before" must appear in the evidence or the
# user's own question. Run 1 showed that with broader retrieved context the model invented an airport buffer (S04, W04).
_WORDNUM = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "half an": "0.5", "half a": "0.5", "an": "1", "a": "1"}
_RULE = re.compile(r"\b(\d+(?:\.\d+)?|one|two|three|four|five|six|half an?|an|a)\s*-?\s*(hours?|hrs?|minutes?|mins?)\b"
                   r"(?=[^.]{0,50}\b(before|prior to|ahead of|in advance|early)\b)", re.I)


def _norm_dur(num: str, unit: str) -> str:
    n = _WORDNUM.get(num.lower(), num)
    u = "h" if unit.lower().startswith(("h",)) else "m"
    return f"{n}{u}"


def _durations(text: str) -> set:
    found = {_norm_dur(m.group(1), m.group(2)) for m in re.finditer(r"\b(\d+(?:\.\d+)?|one|two|three|four|five|six|half an?)\s*-?\s*(hours?|hrs?|minutes?|mins?)\b", text, re.I)}
    return found


def ungrounded_time_rules(answer: str, evidence: str, question: str) -> list:
    allowed = _durations(evidence) | _durations(question)
    return [m.group(0) for m in _RULE.finditer(answer or "") if _norm_dur(m.group(1), m.group(2)) not in allowed]


def set_retriever(r: Optional[Retriever]) -> None:
    global _RETRIEVER
    _RETRIEVER = r


def default_retriever(embed_fn=None) -> Retriever:
    recs, _ = load_corpus(ROOT / RAG_CFG["corpus"]["path"])
    return Retriever(recs, RAG_CFG, embed_fn)


def _base(question, versions_extra):
    return {"action": None, "status": None, "message": None, "result": None, "warnings": [], "reason": None,
            "model_called": False, "model_attempts": 0, "execution_status": "OK", "model_latency_s": None,
            "input_tokens": None, "output_tokens": None, "raw_output": None,
            "versions": {"service": SERVICE_VERSION_V2, "v1_service": V1.SERVICE_VERSION, "schema": V1.SCHEMA_VERSION,
                         "input_policy": V1.POLICY["policy_id"], "guardrails": V1.GUARD["guardrails_version"],
                         "rag_config": RAG_CFG["rag_config_version"], **versions_extra}}


def integrated_service_v2(payload: dict, method: Optional[str] = None) -> dict:
    t0 = time.perf_counter()
    q = payload.get("question")
    method = method or RAG_CFG.get("selected_method") or "bm25"
    vx = {"retrieval_method": method, "embedding_model": RAG_CFG["embedding_model"]["model_id"] + "@" + str(RAG_CFG["embedding_model"]["revision"])[:12]}
    # 1. existing input controls first: refused or invalid questions never reach retrieval or the model
    action, reason, clean, warns = V1.input_check({"question": q, "evidence": ""})
    if action in ("REFUSE", "REVIEW"):
        out = V1.run_service({"question": q, "evidence": ""})
        out["versions"].update({"service": SERVICE_VERSION_V2, "v1_service": V1.SERVICE_VERSION, "rag_config": RAG_CFG["rag_config_version"], **vx})
        out["retrieval"] = {"skipped": "input stopped before retrieval", "retrieved_ids": [], "evidence_ids": []}
        out["service_latency_s"] = round(time.perf_counter() - t0, 3)
        return out
    # 2. retrieval (failure-safe)
    try:
        if _RETRIEVER is None:
            raise RuntimeError("retriever not initialised")
        t_r = time.perf_counter()
        res = _RETRIEVER.search(clean["question"], method=method)
        r_lat = round(time.perf_counter() - t_r, 3)
        browse = payload.get("browse_state")            # set only by the trip workflow for a vague follow-up (2.1.0)
        if (browse in RAG_CFG["gazetteer"] and res["filter_applied"] and res["states"] == [browse]
                and res["candidates"] and not res["gate_passed"]):
            res["gate_passed"], res["hits"] = True, res["candidates"]
            res["warnings"] = res["warnings"] + [f"RAG-GATE: state browse for {browse}; relevance gate not applied (state filter kept)"]
    except Exception as e:
        out = _base(q, vx)
        out.update(action="REVIEW", status="RETRIEVAL_ERROR", message=MSG_RETRIEVAL_DOWN, execution_status="ERROR",
                   reason=f"retrieval error: {type(e).__name__}", warnings=warns)
        out["retrieval"] = {"error": type(e).__name__, "retrieved_ids": [], "evidence_ids": []}
        out["service_latency_s"] = round(time.perf_counter() - t0, 3)
        return out
    meta = {"method": res["method"], "states": res["states"], "filter_applied": res["filter_applied"],
            "gate_value": round(res["gate_value"], 4), "gate_threshold": res["gate_threshold"], "gate_passed": res["gate_passed"],
            "dense_gate": None if res.get("dense_gate") is None else round(res["dense_gate"], 4),
            "retrieved_ids": [h["record_id"] for h in res["candidates"]], "retrieval_latency_s": r_lat,
            "warnings": res["warnings"]}
    # 3. relevance gate: nothing relevant → INSUFFICIENT_EVIDENCE without a model call
    if not res["gate_passed"]:
        out = _base(q, vx)
        out.update(action="ALLOW", status="INSUFFICIENT_EVIDENCE", message=MSG_NO_EVIDENCE,
                   reason="RAG-GATE: no record above the relevance threshold", warnings=warns + res["warnings"])
        out["retrieval"] = {**meta, "evidence_ids": []}
        out["service_latency_s"] = round(time.perf_counter() - t0, 3)
        return out
    evidence, used = build_evidence(res["hits"])
    # 4. unchanged V1 pipeline: guardrails IN-06/IN-07 run on the retrieved evidence, OUT-02 checks refs ⊆ retrieved ids
    out = V1.run_service({"question": q, "evidence": evidence})
    out["versions"].update({"service": SERVICE_VERSION_V2, "v1_service": V1.SERVICE_VERSION, "rag_config": RAG_CFG["rag_config_version"], **vx})
    out["warnings"] = out["warnings"] + res["warnings"]
    if out["action"] in ("ALLOW", "TRANSFORM") and out["status"] == "ANSWERED" and out.get("result"):
        bad = ungrounded_time_rules(out["result"].get("answer", "") + " " + " ".join(out["result"].get("needs_check", [])), evidence, clean["question"])
        if bad:                                   # downgrade: an unsupported rule is treated as missing evidence
            out.update(status="INSUFFICIENT_EVIDENCE", message=MSG_NO_EVIDENCE, reason=f"V2-OUT-07: ungrounded time rule {bad}")
            out["warnings"] = out["warnings"] + [f"V2-OUT-07: removed ungrounded time rule {bad}"]
    out["retrieval"] = {**meta, "evidence_ids": used, "evidence_chars": len(evidence)}
    out["service_latency_s"] = round(time.perf_counter() - t0, 3)
    return out
