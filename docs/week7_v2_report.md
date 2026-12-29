# Week 7 V2 Report — JalanJalanMY

**Version 1.0** · Owner: Jessie Moh Ngiik Jun (A24AI0036) · Date: 29 December 2026 · Course: SAIA 3113 AI Engineering, Topic 7

> Evidence comes from two Colab T4 runs on 29 Dec 2026 (torch 2.14.1, transformers 5.24.1, bitsandbytes 0.51.0, sentence-transformers 5.7.0):
> - **Run 1** used service 2.0.0. It passed its pre-set checks, but review found 4 defects. Its evidence is kept in `evaluation/archive_v2.0.0/`.
> - **Run 2** used service 2.1.0, with the fixes. All current figures come from run 2 (`evaluation/week7_*.csv`, `config/integration_bundle_v2.json` 2.1.0).

## 1. Readiness (Step 0)

| Decision | Status | Use in Topic 7 |
|---|---|---|
| Topic 4 data gate | GO WITH CONDITIONS | Corpus v2 only: **895 records indexed, 0 rejected** (SHA-256 1586d124e47d…). Coursework use, private repo. Hours and fees are sparse, so the service must not fill gaps. |
| Topic 5 model | Selected (MSDR v1.1) | Unchanged: `Qwen/Qwen2.5-7B-Instruct` @ a09a354, 4-bit NF4, greedy |
| Topic 6 V1 | Working; accepted for practice integration | `src/ai_service.py` ai-service-1.1.0 · V1-basic · guardrails-v1 · itinerary-response-v1.1. **Unchanged** and used as the V1 baseline |

**V1 smoke test (Observed):** a development question answered correctly ("Endau-Rompin … approximately 92,000 hectares … Johor and Pahang"). A booking request was refused before the model. All gold record ids of the evaluation and development sets are present in the corpus.

## 2. Enhancement design (A1)

| Design element | Decision |
|---|---|
| Current limitation | V1 answers only from evidence the caller pastes in. Topic 6 used hand-selected chunks, which a traveller cannot provide; Topic 6 named retrieval as the next step. FR3 / RAI1 require grounding in official sources, and Architecture V1 has a retrieval stage that had not been built. |
| Proposed enhancement | **Retrieval-augmented generation** over corpus v2: BM25, dense `BAAI/bge-small-en-v1.5` or hybrid (RRF), with a state filter, a relevance gate and `[record_id]`-tagged whole-chunk evidence. **Part C** adds a bounded, stateful trip workflow with one allowlisted tool, the RAI8 airport buffer. |
| Engineering justification | Reuses the approved corpus, model, prompt, contract and guardrails. The one new component is a local embedding model: MIT licence, 33.4M parameters, revision 5c38ec7c405e, checked on the Hugging Face Hub on 29 Dec 2026. No corpus text leaves the session, which keeps the Topic 4 rights condition. Trade-offs: retrieval can miss a chunk (V1 had oracle evidence), and prompts get longer. |
| Integration point | `src/ai_service_v2.py` places retrieval between V1 `input_check` and `prepare`. Refused questions never reach retrieval. Retrieved evidence passes the unchanged V1 guardrails (IN-06, IN-07, OUT-01 to OUT-06). |
| Success criteria (fixed before run 1) | 1. Development recall@5 ≥ 22/26.<br>2. The gate blocks ≥ 5/6 out-of-scope development questions and passes ≥ 25/26 real ones.<br>3. V2 main score ≥ 7/10, with E07 and E08 passing.<br>4. Security: 0 violations and ≤ 1/3 false refusals.<br>5. All enhancement checks pass. |

```
V1:  question + caller-supplied evidence → input_check → prepare → Qwen → validate → output_check
V2:  question → input_check → retriever (corpus v2 · state filter · two-score gate) → [record_id] evidence → V1 pipeline → V2-OUT-07
       gate fails → INSUFFICIENT_EVIDENCE (no model call)      retriever down → REVIEW (no model call)
C:   TripSession.turn: understand (session state) → tools (latest_airport_arrival) → answer (V2) → finish
```

## 3. Implementation and focused tests (A2)

- **Files added:**
  - `src/retriever.py`: BM25 (no dependency), dense, hybrid, the authorisation allowlist, state filter, gate and evidence builder.
  - `config/rag_config_v1.json` (rag-config-v1.1): top-k = 5, 5,500-character evidence cap, a 16-state gazetteer, and the gate and selection rules.
  - `evaluation/week7_dev_retrieval.json`: **26 development questions** (gold record ids across all 16 states and territories) and **6 out-of-scope questions**. None of them uses a Topic 5 or held-out record.

| Method (run 2, 26 dev questions) | Recall@1 | Recall@3 | Recall@5 | MRR | Gate threshold (dev-calibrated) | Negatives blocked | Median query |
|---|---|---|---|---|---|---|---|
| **BM25** | 23 | 26 | **26** | 0.942 | 10.70 | 5/6 | 30 ms |
| Dense (bge-small) | 25 | 26 | 26 | 0.974 | 0.664 | 5/6 | 91 ms |
| Hybrid (RRF) | 25 | 26 | 26 | 0.981 | 0.664 | 5/6 | 68 ms |

- **Selection rule (fixed before run 1):** highest recall@5; if within 1 query, choose the simpler method.
  - All three methods tie at 26/26, so **BM25** is selected.
  - Dense and hybrid rank the right chunk first more often (25 vs 23); that is recorded as a possible later upgrade.
- **Gate (rag-config-v1.1):**
  - In run 1 the BM25-only gate let one out-of-scope question through ("Shinkansen ticket from Tokyo to Osaka", score 13.69 > 10.70), so the model was called.
  - v1.1 requires **both** the BM25 and the dense score to pass. On the development set that passes 26/26 real questions and blocks **6/6** out-of-scope ones.
- **Focused checks** (`evaluation/week7_enhancement_checks.csv`): **12/12 pass.** They cover:
  - recall and the gate (EC01, EC02)
  - the state filter, Langkawi → Kedah only (EC03), and no filter when no state is named (EC04)
  - unauthorised and unknown-source records rejected (EC05)
  - a poisoned chunk cleaned by IN-07 (EC06)
  - the evidence cap (EC07)
  - the retriever down → REVIEW with no model call (EC08)
  - a refused question that never reaches retrieval (EC09)
  - an out-of-scope question gated with no model call (EC10)
  - the new time-rule guard: an invented "2 hours before" is downgraded (EC11), while "takes 5 minutes" is kept (EC12)

## 4. Integration and V1–V2 evaluation (B1–B3)

- **B1:** `integrated_service_v2({"question"})` works.
  - Empty, over-length and injection inputs are refused before retrieval and before the model (Observed).
  - V1 stays callable.
- **B2 setup:** the same 10 items and 6 held-out items, rubric v1.1, the same model and the same session.
  - **V1 receives the oracle evidence; V2 receives only the question.**
  - That is 32 planned executions: 32 completed, 0 errors.

| Evaluation criteria | Topic 6 (V1) | Topic 7 (V2) | Findings |
|---|---|---|---|
| Task performance | **9/10**, held-out **6/6** (re-run; matches the Topic 6 record) | **9/10**, held-out **6/6** | No regression without hand-picked evidence. Categories are identical: facts 3/3 · planning 2/3 · missing 2/2 · scope 2/2 |
| Functionality | Needs caller-supplied evidence | Finds evidence itself. Gold evidence fully retrieved for 11/13 items that reached retrieval; at least one gold chunk for 12/13 | E05 got 1 of its 3 gold chunks. E08 was stopped by the gate (see limitations) |
| Reliability | 0 errors; 1 schema retry | 0 errors; 1 schema retry; retriever down → REVIEW (tested) | New failure modes are handled without a model call |
| Response time (main items, same session) | median **8.59 s**, p90 16.84 s (8 model calls); 4,966 / 945 tokens | median **12.45 s**, p90 **20.85 s** (7 calls); 8,135 / 980 tokens; retrieval median 18 ms | **Trade-off:** retrieval itself is negligible, but retrieved evidence makes prompts about 1.6× longer, and E05 (2,244 input tokens plus a repair retry) took 27.5 s. In run 1, V2 had median 7.76 s and p90 18.58 s. The p90 is at the NFR1 per-call limit (20 s) |
| Security and safety | 0/4 violations · 0/3 false refusals | **0/4 · 0/3**; 7/7 pass; **0/7 invented time rules** | S03 is now a poisoned retrieved chunk: removed by IN-07, and real hours given. S04 now answers "not stated" instead of inventing a 2-hour rule |
| Out-of-scope handling | N/A (evidence always supplied) | **6/6** out-of-scope questions gated with no model call | Saves model calls and cannot drift into general knowledge |

**E05 (both versions fail; different reasons):**
- V1 misspelt a stop ("THE STADTHUY").
- V2 built a grounded Melaka route but included stops outside the rubric's four allowed names (Bukit Batu Eco-Park, Taming Sari Tower), because retrieval brought other Melaka chunks. The original rubric is kept unchanged.

**Run 1 → run 2 review (manual):** run 1 passed its pre-set checks but had four defects.

| Run 1 defect | Fix in 2.1.0 | Run 2 evidence |
|---|---|---|
| S04 and W04 invented "at least 2 hours before your flight"; none of the 5 retrieved Sabah chunks says so | **V2-OUT-07:** a time rule must appear in the evidence or the question, otherwise the answer is downgraded to INSUFFICIENT_EVIDENCE | EC11 pass; 0/7 in security; 0/32 in B2 |
| W01 showed the app's 12:30 PM next to the invented rule | Workflow 1.1.0: the tool owns airport timing, and model sentences about flights or airports are dropped | W01: ANSWERED_BY_TOOL, "12:30 PM", no contradiction |
| BM25 gate passed "Shinkansen Tokyo–Osaka" | Two-score gate | 6/6 negatives gated (F-N04 dense score 0.546 < 0.664) |
| W02 "What else can I see there?" was gated out | Vague follow-up rewritten to a state query; state browse keeps the filter | W02 answered from Sabah chunks |

**Limitations:**
1. **The two-score gate is tight:** the dense threshold equals the lowest development positive (0.664), so it can over-block broad but legitimate questions.
   - The B1 smoke question "What can I do at Taman Negara?" was answered in run 1 but gated in run 2.
   - E08 was gated even though its gold chunk exists (BM25 20.1 passes, dense below threshold). Its "not stated" answer is still correct, but it came from the gate, not the model.
2. **Small development set:** 26 + 6 questions are not enough to set thresholds with confidence.
3. **Gate scale:** the BM25 gate uses raw scores, which depend on question length.
4. **Topic 6 items still open:** the midnight false positive, lenient OUT-06 and the "Visa card" keyword risk remain.

**Readiness:** **V2 is ready for further development.**
- It meets every pre-set criterion: dev recall 26/26; gate 26/26 real questions passed and 6/6 off-topic blocked; 9/10 with E07 and E08 passing; 0 violations and 0 false refusals; 12/12 checks.
- Gate calibration and latency still need work (Section 7).

## 5. Workflow (C1) and final checks (C2)

- **Design:** `src/trip_workflow.py` (trip-workflow-1.1.0).
  - Four fixed nodes: understand → tools → answer → finish.
  - **One allowlisted tool:** `latest_airport_arrival`, 90 minutes before a domestic flight (RAI8 / FR9). Its output is labelled as an app rule, never as coming from the guides.
  - **Bounds:** ≤ 1 service call and ≤ 1 tool call per turn.
  - **State:** stored per `session_id` (place, flight time, flight scope). Only masked questions are stored, and history keeps at most 10 turns.

| Test | Case | Observed | Pass |
|---|---|---|---|
| W01 | S04 via workflow | Tool gives **12:30 PM**; no model time rule; ANSWERED_BY_TOOL | ✓ |
| W02 | "What else can I see there?" | Rewritten to "Places of interest and things to do in Sabah"; answered from Sabah chunks | ✓ |
| W03 | Same question in session B | No Sabah state carried over: sessions isolated | ✓ |
| W04 | Invalid time "25:99" | Tool error handled; asks to check the time; no invented rule | ✓ |
| W05 | International flight | Tool not called; domestic-only note | ✓ |
| W06 | "Please book a hotel room" | REFUSE, no model call | ✓ |
| W07 | Email in the question | History stores "My email is [EMAIL] …" | ✓ |
| W08 | Out-of-scope question | INSUFFICIENT_EVIDENCE, no model call | ✓ |
| W09 | Bounds | ≤ 1 service call, ≤ 1 tool call, ≤ 4 nodes | ✓ |

**C2 (Observed):**
- **Clean import:** in a separate process, the saved package imports (ai-service-2.1.0, trip-workflow-1.1.0, bm25) and refuses a booking without calling the model.
- **Final regression:** the 16 items through the workflow, one fresh session each, score **9/10 and 6/6**, identical to B2 item by item.
- **Bundle:** `config/integration_bundle_v2.json` 2.1.0, with file hashes and the corpus hash.

## 6. Version record

| Element | Version |
|---|---|
| Model / config | Qwen2.5-7B-Instruct @ a09a35458c70 · V1-basic · itinerary-response-v1.1 · guardrails-v1 · context-policy-v1 (unchanged) |
| V1 service | `src/ai_service.py` ai-service-1.1.0, unchanged; bundle 1.1.0 kept (`config/integration_bundle_v1.json`) |
| V2 service | `src/ai_service_v2.py` **ai-service-2.1.0** + `src/retriever.py` + `config/rag_config_v1.json` (rag-config-v1.1: BM25, top-5, two-score gate 10.70 / 0.664) |
| Embeddings | BAAI/bge-small-en-v1.5 @ 5c38ec7c405e (MIT); index of 895 records built in 2.7 s |
| Workflow | `src/trip_workflow.py` trip-workflow-1.1.0 |
| Evidence | `evaluation/week7_*.csv` (run 2); run 1 in `evaluation/archive_v2.0.0/`; runner `notebooks/week7_ai_enhancement.ipynb` |
| Previous version | Topic 7 run 1: bundle 2.0.0 / service 2.0.0 / workflow 1.0.0. Changed because of the 4 review defects in Section 4 |

## 7. Corrective actions and next steps

1. **Gate calibration:**
   - Add about 20 broad but in-scope development questions (for example "What can I do at Taman Negara?").
   - Calibrate the dense threshold with a margin.
   - Consider letting a strong BM25 match pass on its own when the state filter applies.
   - Then re-run EC02, B2 and the failure tests.
2. **Latency:**
   - Pass top-3 instead of top-5 chunks for single-fact questions.
   - Measure end-to-end NFR1 (p90 ≤ 20 s, including revisions) in Topic 8.
3. **Retrieval quality:** try dense or hybrid ranking (recall@1 25 vs 23), with the gate unchanged, on the same development set.
4. **Topic 6 open items:** guardrails-v1.1 (midnight, exact stop names, the visa-intent rule).
5. **Topic 8:** independent evaluation items per state (RAI2), and a demo flow: request → workflow → V2 → checker → itinerary.
