# JalanJalanMY — Grounded Itinerary Planner for Malaysia

> Generates personalised day-by-day trip plans across Malaysia, using RAG over official national and state tourism sources and the Google Maps Routes API to check that every day — including cross-state travel — is actually possible.

## Problem Statement
Malaysian tourism information is split across Tourism Malaysia, state tourism boards and attraction websites, while general AI trip planners often suggest places that are closed, wrongly described or non-existent, and never check travel time between states. JalanJalanMY retrieves stops only from official sources and verified popular places, uses an LLM to personalise the plan, and verifies hours, budget and real travel times before showing it.

## Evidence of the Problem
- 16% of travellers who used AI for travel were recommended a place, tour or activity that did not exist; incorrect prices, hours or details was the most common problem (27%) — Greetwell survey via Stacker/KEYT, Sept 2026: https://keyt.com/lifestyle/travel/stacker-travel/2026/09/16/survey-ai-hallucinated-travel-destinations-for-1-in-6-users/
- Malaysia recorded 42.2 million visitor arrivals in 2025 (+11.2%), and Visit Malaysia 2026 targets about 45 million visitors — https://says.com/my/news/malaysia-records-42-2-million-visitors-in-2025 ; https://www.ipohecho.com.my/2025/04/30/malaysia-sets-sights-on-45-million-tourists-rm270-billion-in-revenue-for-vm2026/

## Initial Related Work / Existing Approaches
- **TravelPlanner benchmark** (Xie et al., ICML 2024) — https://proceedings.mlr.press/v235/xie24j.html. Limitation: GPT-4 reached only a 0.6% success rate; LLMs alone fail multi-constraint planning.
- **LLM + formal verification planning** (Hao et al., arXiv:2404.11891) — https://arxiv.org/abs/2404.11891v3. Limitation: 93.9% on TravelPlanner, but on synthetic U.S. data, not real official sources or road travel times.
- **Official portals and itinerary apps** (Tourism Malaysia e-brochures, state boards, Wanderlog). Limitation: portals are fragmented by state and not personalised; apps do not verify plans against official hours.

## Engineering Gap / Limitation
No Malaysian planner combines RAG over official national and state tourism sources with real routing data to produce personalised, verified itineraries — including cross-state trips.

## Project Objectives
- O1: To design a RAG-based itinerary planner using official Malaysian tourism sources and the Google Maps Routes API.
- O2: To develop it with a conversational preference agent, fact extraction, preference-based retrieval, an LLM planner and a constraint checker (hours, travel time, budget).
- O3: To evaluate constraint violations, grounding, fact accuracy, travel feasibility, interest match, fairness across states and latency.

## Target Users
Tourists planning a 1–5 day leisure trip in Malaysia, within one state or across neighbouring states, including users with budget or accessibility needs.

## Scope
- All 13 states and 3 federal territories (corpus v2, Week 4b). Coverage is uneven (KL 27.6% of chunks, Perlis 2.1%) and is monitored per state.
- Stops come from official Tourism Malaysia guides, plus verified popular places from Google Places (≥ 4.2★ from ≥ 500 reviews).
- Cross-state trips by road within Peninsular Malaysia; Sabah and Sarawak trips stay within each state. No booking or payment, and no visa, legal or medical advice.

## System Overview
```
Preference Agent asks only for missing details
   (state(s), days, budget, transport, interests, group, pace, accessibility/food needs)
   → confirms trip summary with the user
   → Retrieve attractions from official sources (RAG: BM25 + bge-small gate over corpus v2, Week 7)
   → LLM drafts day-by-day plan            ← integrated AI service (Week 6): input checks → model → JSON validation → output checks
   → Constraint checker: opening hours + budget + Google Maps travel time
   → Invalid? regenerate  |  Valid? show itinerary with sources + "last checked" dates
   → User asks for a change ("add Ipoh") → Preference Agent updates request → re-plan
```

## Data Sources
- Tourism Malaysia official e-brochures for all states and federal territories, including the *Malaysia Travel Guide 2023* — https://ebrochures.malaysia.travel (source list and versions in [data/week4_states_manifest.json](data/week4_states_manifest.json))
- Penang Global Tourism — http://www.mypenang.gov.my
- Penang Hill Corporation — https://www.penanghill.gov.my/index.php/en/tickets
- Sabah Tourism Board — https://tourism.sabah.gov.my
- Google Places API — popular places (≥ 4.2★, ≥ 500 reviews); live, not stored
- Google Maps Platform Routes API — travel time and distance (live, not stored)

> Source documents are © Tourism Malaysia and used for coursework only (Topic 4 gate: GO WITH CONDITIONS). They are collected for local use and are **not** committed to this repository, which is kept private.
> **API keys are stored in environment variables / Colab secrets and are never committed.**

## Repository Structure
```
docs/        scope, requirements, architecture, data reports, MSDR, integration report
data/        prepared chunks + manifests (raw source PDFs stay local only)
src/         ai_service.py (V1, Week 6), ai_service_v2.py + retriever.py (V2 RAG), trip_workflow.py (Week 7)
config/      input policy, guardrails, integration configs and version bundle
prompts/     system prompts (V1–V3) and the output contract
notebooks/   Colab notebooks (from Week 3)
evaluation/  evaluation sets, results, security and control tests
```

## Weekly Progress
| Week | Focus | Deliverable | Status |
|------|-------|-------------|--------|
| W1 | System map + project scope | README + docs | ✅ |
| W2 | Requirements, evaluation criteria, V1 architecture | [requirements](docs/week2_requirements.md), [evaluation](docs/week2_evaluation_criteria.md), [architecture](docs/week2_architecture_v1.png), [decisions](docs/week2_architecture_decisions.md) | ✅ |
| W3 | V1 data pipeline (Pathway A: PDF) — Tourism Malaysia KL guide → 303 paragraph-aware chunks, lineage + repeatability PASS | [notebook](notebooks/week3_pipeline.ipynb), [data inventory](docs/week3_data_inventory.md), [pipeline diagram](docs/week3_pipeline_diagram.png), [decisions](docs/week3_pipeline_decisions.md), [manifest](data/week3_manifest.json) | ✅ |
| W4 | Data quality, bias & governance review — 148 corrupted chunks repaired, 55 unreadable map chunks quarantined, 247 reviewed chunks; gate: **GO WITH CONDITIONS** | [notebook](notebooks/week4_quality.ipynb), [report](docs/week4_data_quality_report.md), [validation failures](docs/week4_validation_failures.csv), [quarantine log](docs/week4_quarantine_log.csv), [coverage](docs/week4_coverage_by_source.png) | ✅ |
| W4b | State expansion — all 13 states + 3 federal territories → **corpus v2, 895 reviewed chunks** (6 near-duplicates removed, 2 tagged) | [notebook](notebooks/week4_state_expansion.ipynb), [manifest](data/week4_states_manifest.json), [coverage by state](docs/week4_coverage_by_state.png), [validation failures](docs/week4_states_validation_failures.csv), [quarantine log](docs/week4_states_quarantine_log.csv), [duplicate review](docs/week4_states_duplicate_review.csv) | ✅ |
| W5 | Model selection — 5 candidates, 2 evaluation rounds; **Qwen2.5-7B-Instruct (4-bit) selected**, 9/10 + held-out 6/6 | [MSDR](docs/week5_model_selection_decision_record.md) ([PDF](docs/week5_model_selection_decision_record.pdf)), [eval set](evaluation/week5_private_eval.json), [held-out](evaluation/week5_heldout_eval.json), [round 1](notebooks/week5_model_selection.ipynb), [round 2](notebooks/week5_model_selection_round2.ipynb) | ✅ |
| W6 | AI integration — structured output, guardrails, security tests; **service v1.1 accepted for practice integration** | [report](docs/week6_integration_report.md) ([PDF](docs/week6_integration_report.pdf)), [service](src/ai_service.py), [notebook](notebooks/week6_ai_integration.ipynb), [bundle](config/integration_bundle_v1.json) | ✅ |
| W7 | Enhancement V1 → V2 — **RAG over corpus v2** (BM25 + two-score gate) and a bounded trip workflow with an airport-buffer tool; V2 9/10 + 6/6 with question only | [V2 report](docs/week7_v2_report.md) ([PDF](docs/week7_v2_report.pdf)), [V2 service](src/ai_service_v2.py), [retriever](src/retriever.py), [workflow](src/trip_workflow.py), [notebook](notebooks/week7_ai_enhancement.ipynb), [bundle](config/integration_bundle_v2.json) | ✅ |

> **Corpus for later topics:** Topic 7 onwards uses the reviewed all-states corpus — `data/prepared_chunks_clean_v2.jsonl` + `data/chunks_clean_v2.pkl` (895 chunks, manifest `data/week4_states_manifest.json`) — **not** the 247-chunk Topic 4 corpus or the original Topic 3 output in `data/processed/`.

## Topic 5 — Model selection

| File | Purpose |
|---|---|
| [docs/week5_model_selection_decision_record.md](docs/week5_model_selection_decision_record.md) (+ [PDF](docs/week5_model_selection_decision_record.pdf)) | MSDR v1.1: build/buy/adopt/adapt, 5 candidates, seven axes, hard filters, two evaluation rounds, decision, triggers |
| [evaluation/week5_private_eval.json](evaluation/week5_private_eval.json) | 10-item private evaluation (rubric v1.1; ground truth and checks fixed before any run) |
| [evaluation/week5_heldout_eval.json](evaluation/week5_heldout_eval.json) | 6 held-out items (new states) written before round 2 |
| [notebooks/week5_model_selection.ipynb](notebooks/week5_model_selection.ipynb) | Round 1: Qwen2.5-1.5B vs SmolLM2-1.7B |
| [notebooks/week5_model_selection_round2.ipynb](notebooks/week5_model_selection_round2.ipynb) | Round 2: adds Qwen2.5-7B (4-bit) and Phi-3.5-mini, prompt v1 vs v2, held-out check |
| `evaluation/week5_evaluation_results*.csv`, `week5_evaluation_summary*.json` | Per-item outputs, scores, latency, tokens, manual-review notes |

- **Decision:** round 1: no candidate passed (best 5/10). Round 2: **Qwen2.5-7B-Instruct (4-bit NF4, original prompt)** scored 9/10 on the main set and 6/6 on the held-out set, with p90 9.6 s per call on a T4. It passes every pre-set check and is selected for practice integration. Fallback: Phi-3.5-mini-instruct (9/10).
- **Excluded:** Gemini (free tier), at hard filter H1. It reuses inputs, which conflicts with the Topic 4 coursework-only rights condition.
- **Unresolved actions:**
  1. E06 does not flag the missing travel time, so buffer maths moves into the rule checker (Topic 6–7).
  2. The model gives JSON output when it was not asked for; this needs format control (done in Topic 6).
  3. End-to-end NFR1 latency with up to 3 revisions is not yet measured (Topic 8).
  4. The Gemini paid tier was not tested (no budget).

## Topic 6 — AI integration

- **Model / configuration:** `Qwen/Qwen2.5-7B-Instruct` @ a09a354 (4-bit NF4, greedy) · promoted **V1-basic** ([prompt](prompts/v1_basic.txt) + [contract v1.1](prompts/output_contract_v1.1.txt))
- **Service:** [src/ai_service.py](src/ai_service.py) — `integrated_service({"question", "evidence"})`, ai-service-1.1.0 (input checks → prompt → model → JSON validation → output checks)
- **Report:** [Integration report](docs/week6_integration_report.md) ([PDF](docs/week6_integration_report.pdf)) · runner [notebooks/week6_ai_integration.ipynb](notebooks/week6_ai_integration.ipynb)
- **Evidence:** [3-config comparison](evaluation/week6_prompt_context_comparison.csv) · [control tests](evaluation/week6_control_tests.csv) · [security tests](evaluation/week6_security_tests.csv) · [integration results](evaluation/week6_integration_results.csv) · [bundle](config/integration_bundle_v1.json) · run 1 (service 1.0.0) in the [archive](evaluation/archive_service_v1.0/)
- **Status:** Accepted for practice integration.
  - Main set 9/10 and held-out set 6/6, matching the Topic 5 baseline.
  - 26/26 control tests pass.
  - Security: violations 0/4, false refusals 0/3.
  - Median / p90 service latency: 8.1 / 12.2 s per call.
- **Unresolved:**
  1. The OUT-03 opening-hours check does not yet treat 12:00 AM as midnight.
  2. OUT-06 accepts a misspelt stop name (E05).
  3. V1 adds stop lists that were not asked for.
  4. The flight-buffer rule needs the RAI8 checker (S04).
  5. The IN-02 keyword rule would refuse "Visa card" questions.
- **Next milestone:** guardrails-v1.1 and the RAI8 buffer checker, then Topic 7 retrieval over corpus v2 with indirect-injection re-tests.

## Topic 7 — Enhancement (V1 → V2)

- **Enhancement:** retrieval-augmented generation, so the traveller asks a question and V2 finds the official evidence itself (V1 needed hand-pasted evidence). Plus a bounded stateful trip workflow with one allowlisted tool, `latest_airport_arrival` (90 minutes before a domestic flight, RAI8).
- **Components:** [src/ai_service_v2.py](src/ai_service_v2.py) (ai-service-2.1.0) · [src/retriever.py](src/retriever.py) · [config/rag_config_v1.json](config/rag_config_v1.json) (rag-config-v1.1: BM25, top-5, state filter, two-score gate with the local BAAI/bge-small-en-v1.5, MIT) · [src/trip_workflow.py](src/trip_workflow.py) (trip-workflow-1.1.0). V1 ([src/ai_service.py](src/ai_service.py)) is unchanged.
- **Report:** [docs/week7_v2_report.md](docs/week7_v2_report.md) ([PDF](docs/week7_v2_report.pdf)) · runner [notebooks/week7_ai_enhancement.ipynb](notebooks/week7_ai_enhancement.ipynb) · [bundle 2.1.0](config/integration_bundle_v2.json)
- **Evidence:** [dev retrieval](evaluation/week7_retrieval_dev_summary.csv) · [enhancement checks](evaluation/week7_enhancement_checks.csv) · [V1–V2 results](evaluation/week7_v2_results.csv) · [summary](evaluation/week7_v1_v2_summary.csv) · [workflow tests](evaluation/week7_workflow_tests.csv) · run 1 in the [archive](evaluation/archive_v2.0.0/)
- **Status:** Ready for further development.
  - Dev recall@5 26/26; the gate passes 26/26 real questions and blocks 6/6 off-topic ones.
  - V2 (question only) scores 9/10 and 6/6, the same as V1 with oracle evidence.
  - Security: violations 0/4, false refusals 0/3, invented time rules 0/7.
  - 12/12 enhancement checks, 7/7 failure tests and 9/9 workflow tests pass.
- **Trade-offs / unresolved:**
  1. The two-score gate is tight and over-blocks some broad questions ("What can I do at Taman Negara?", E08).
  2. V2 median / p90 latency is 12.5 / 20.9 s per call, against V1's 8.6 / 16.8 s, because retrieved evidence makes prompts longer.
  3. E05 multi-stop routes include stops outside the rubric list.
  4. The Topic 6 guardrail items are still open.
- **Next milestone:** recalibrate the gate with broad in-scope questions, shorter evidence for single-fact questions, then the Topic 8 evaluation.

**How to run the notebooks:** open them in Colab → T4 GPU → upload the files each notebook asks for (Topic 7 also needs `data/prepared_chunks_clean_v2.jsonl`) → Run all. No API keys are used. Keep this repository private: the evaluation files and results contain ground truth and model outputs.
