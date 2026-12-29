"""JalanJalanMY retriever (Topic 7 enhancement): BM25, dense (bge-small-en-v1.5) or hybrid (RRF) over corpus v2.

Controls built in:
  - authorisation: only records whose id matches the corpus pattern AND whose source id is approved are indexed
  - state filter: if exactly one state/territory is named, retrieve within it (fallback to all states, with a warning)
  - relevance gate: below the calibrated threshold no evidence is returned (the service answers INSUFFICIENT_EVIDENCE)
  - evidence cap: whole chunks only, up to max_evidence_chars, each tagged [record_id] for the V1 guardrails
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Callable, List, Optional

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RAG_CFG = json.loads((ROOT / "config/rag_config_v1.json").read_text(encoding="utf-8"))

_STOP = set("""a an the and or of to in on at for from by with is are was were be been it its this that these those
what which who whom how when where why can could do does did i we you my our your me us there here about into
than then so if as up out over any all some much many more most tell please would should will shall may might
has have had near get go going one two""".split())


def tokenize(text: str) -> List[str]:
    return [t for t in re.findall(r"[a-z0-9]+(?:'[a-z]+)?", text.lower()) if t not in _STOP and len(t) > 1]


class BM25:
    def __init__(self, docs: List[List[str]], k1=1.5, b=0.75):
        self.k1, self.b, self.docs = k1, b, docs
        self.N = len(docs)
        self.avgdl = sum(map(len, docs)) / max(self.N, 1)
        df = Counter(t for d in docs for t in set(d))
        self.idf = {t: math.log(1 + (self.N - n + 0.5) / (n + 0.5)) for t, n in df.items()}
        self.tf = [Counter(d) for d in docs]

    def scores(self, query: List[str]) -> np.ndarray:
        out = np.zeros(self.N)
        for i, (tf, d) in enumerate(zip(self.tf, self.docs)):
            denom_base = self.k1 * (1 - self.b + self.b * len(d) / self.avgdl)
            s = 0.0
            for t in query:
                f = tf.get(t)
                if f:
                    s += self.idf[t] * f * (self.k1 + 1) / (f + denom_base)
            out[i] = s
        return out


def load_corpus(path: Path, cfg: dict = RAG_CFG):
    """Returns (records, rejected). Records failing the authorisation rule are never indexed."""
    pat = re.compile(cfg["corpus"]["record_id_pattern"])
    approved = set(cfg["corpus"]["approved_source_ids"])
    recs, rejected = [], []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        m = r.get("metadata", {})
        rid, sid = m.get("record_id", ""), m.get("source_id", "")
        if pat.match(rid or "") and sid in approved and r.get("text", "").strip():
            recs.append({"record_id": rid, "source_id": sid, "state": m.get("state", ""), "source": m.get("source", ""),
                         "text": re.sub(r"\s+", " ", r["text"]).strip()})
        else:
            rejected.append(rid or "<missing id>")
    return recs, rejected


class Retriever:
    def __init__(self, records: list, cfg: dict = RAG_CFG, embed_fn: Optional[Callable] = None):
        self.cfg, self.records = cfg, records
        self.state_of = np.array([r["state"] for r in records])
        self.bm25 = BM25([tokenize(r["text"]) for r in records], **cfg["bm25"])
        self.embed_fn = embed_fn
        self.doc_vecs = None
        if embed_fn is not None:
            self.doc_vecs = self._norm(embed_fn([r["text"] for r in records], is_query=False))

    @staticmethod
    def _norm(v):
        v = np.asarray(v, dtype=np.float32)
        return v / np.clip(np.linalg.norm(v, axis=1, keepdims=True), 1e-9, None)

    def detect_states(self, question: str) -> List[str]:
        q = " " + re.sub(r"[^a-z0-9.' ]", " ", question.lower()) + " "
        found = [s for s, keys in self.cfg["gazetteer"].items() if any(f" {k} " in q for k in keys)]
        return sorted(set(found))

    def _scores(self, question: str, method: str):
        bm = self.bm25.scores(tokenize(question))
        if method == "bm25":
            return bm, bm
        if self.doc_vecs is None:
            raise RuntimeError(f"method {method!r} needs an embedding model")
        qv = self._norm(self.embed_fn([question], is_query=True))[0]
        dense = self.doc_vecs @ qv
        if method == "dense":
            return dense, dense
        n, k = self.cfg["hybrid"]["candidates"], self.cfg["hybrid"]["rrf_k"]          # hybrid: reciprocal rank fusion
        fused = np.zeros(len(self.records))
        for s in (bm, dense):
            for rank, i in enumerate(np.argsort(-s)[:n]):
                fused[i] += 1.0 / (k + rank + 1)
        return fused, dense

    def search(self, question: str, method: Optional[str] = None, k: Optional[int] = None, use_filter: Optional[bool] = None):
        method = method or self.cfg["selected_method"] or "bm25"
        k = k or self.cfg["top_k"]
        use_filter = self.cfg["state_filter"]["enabled"] if use_filter is None else use_filter
        rank_s, gate_s = self._scores(question, method)
        states, warnings = self.detect_states(question), []
        mask = np.ones(len(self.records), dtype=bool)
        if use_filter and len(states) == 1:
            mask = self.state_of == states[0]
            if not mask.any():
                mask[:] = True; warnings.append(f"state filter {states[0]!r} matched no records; searched all states")
        idx = [i for i in np.argsort(-rank_s) if mask[i]][:k]
        hits = [{**self.records[i], "score": float(rank_s[i]), "gate_score": float(gate_s[i]), "rank": r + 1}
                for r, i in enumerate(idx)]
        gate_value = max((h["gate_score"] for h in hits), default=0.0)
        thrs = self.cfg["gate"]["thresholds"]
        thr = thrs.get(method)
        passed = bool(hits) and (thr is None or gate_value >= thr)
        dense_gate = None
        if self.cfg["gate"].get("mode") == "bm25_and_dense" and self.doc_vecs is not None:   # v1.1: both scores must pass
            qv = self._norm(self.embed_fn([question], is_query=True))[0]
            dense_gate = float((self.doc_vecs[mask] @ qv).max()) if mask.any() else 0.0
            bm_best = float(self.bm25.scores(tokenize(question))[mask].max()) if mask.any() else 0.0
            tb, td = thrs.get("bm25"), thrs.get("dense")
            passed = bool(hits) and (tb is None or bm_best >= tb) and (td is None or dense_gate >= td)
            thr = {"bm25": tb, "dense": td, "bm25_value": round(bm_best, 4), "dense_value": round(dense_gate, 4)}
        return {"method": method, "states": states, "filter_applied": bool(use_filter and len(states) == 1),
                "hits": hits if passed else [], "candidates": hits, "gate_value": gate_value, "gate_threshold": thr,
                "dense_gate": dense_gate, "gate_passed": passed, "warnings": warnings}


def build_evidence(hits: list, max_chars: int = RAG_CFG["max_evidence_chars"]) -> tuple:
    """Whole chunks only, in rank order, each tagged with its record id. Returns (evidence, used_ids)."""
    parts, used, total = [], [], 0
    for h in hits:
        block = f"[{h['record_id']}] {h['text']}"
        if total + len(block) + 2 > max_chars:
            continue
        parts.append(block); used.append(h["record_id"]); total += len(block) + 2
    return "\n\n".join(parts), used


def make_bge_embedder(model_id: str = RAG_CFG["embedding_model"]["model_id"], revision: Optional[str] = None, device=None):
    """Loads bge-small-en-v1.5 with sentence-transformers (Colab). Returns (embed_fn, resolved_revision)."""
    from sentence_transformers import SentenceTransformer
    from huggingface_hub import HfApi
    rev = revision or HfApi().model_info(model_id).sha
    model = SentenceTransformer(model_id, revision=rev, device=device)
    prefix = RAG_CFG["embedding_model"]["query_prefix"]

    def embed(texts, is_query=False):
        texts = [prefix + t for t in texts] if is_query else list(texts)
        return model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
    return embed, rev
