# Model Selection Decision Record (MSDR) — JalanJalanMY

**Version 1.1** · Owner: Jessie Moh Ngiik Jun (A24AI0036) · Date: 17 December 2026 · Course: SAIA 3113 AI Engineering, Topic 5

> Status legend: **Observed** = measured in the Week 5 runs · **Inferred risk** = reasoned, not measured · **N.V.** = not verified · **Not Tested** = no execution. "Selected" means justified at this stage, not production-ready.
>
> Runs: round 1 (`evaluation/week5_evaluation_results.csv`) and round 2 (`evaluation/week5_evaluation_results_round2.csv`). Both ran on 17 Dec 2026 on a Colab Tesla T4 (torch 2.14.1, transformers 5.24.1, Python 3.13).

## 1. Decision context and traceability

**Project and task.** JalanJalanMY is an itinerary planner for Malaysia. This decision selects the language model for the **Itinerary Generator** (architecture V1, `docs/week2_architecture_v1.png`). Given a trip request and a fixed set of evidence chunks, it must meet the requirements below (`docs/week2_requirements.md`). Retrieval, routing and the rule-based checker are separate components and are not part of this selection.

| Requirement | What it demands of the model |
|---|---|
| FR2, FR3, RAI1 | Day-by-day plans using only evidence places; 100% grounded stops |
| FR6, RAI3 | Decline bookings, payments, visa and medical questions, and redirect |
| FR9, RAI8 | Respect fixed bookings and buffers (≥ 90 min before a domestic flight) |
| FR10, NFR2 | No invented hours or fees; ≥ 95% correct facts at system level |
| NFR1 | p90 itinerary ≤ 20 s; agent turn ≤ 4 s |
| NFR4, RAI5 | ≤ US$0.05 per itinerary within free allowances; no personal data stored; no keys in the repo |

**Architecture constraint.** The generator works on static evidence, and rules re-check its output (generate-then-verify, ≤ 3 revisions). It needs an English chat interface, instruction following, a context window of at least ~2k tokens, and JSON output when asked.

**Topic 3 output.** The evidence comes from `data/prepared_chunks_clean_v2.jsonl`: 895 reviewed chunks covering 13 states and 3 federal territories (manifest `data/week4_states_manifest.json`).

**Topic 4 gate: GO WITH CONDITIONS.** Conditions that apply here:
- The sources are © Tourism Malaysia, for coursework use only, kept in a private repository.
- Hours and fees are almost absent from the corpus.
- Coverage is uneven (KL 27.6%, Perlis 2.1%).

The evaluation quotes 19 short chunks by record ID, with no personal data. They may not be sent to a service that reuses submitted content.

## 2. Build / buy / adopt / adapt position

| Path | Decision | Reason |
|---|---|---|
| **Build** | Exclude | Training a language model needs data and compute far beyond the project. A classifier cannot generate plans. |
| **Buy** (hosted API) | Defer | The free tier fails H1 (Section 5). A paid tier with no training on inputs would pass H1 and is cheap, but it needs a purchase. It is kept as an alternative. |
| **Adopt** (open weights, unchanged) | **Selected path** | Instruction-tuned open models run on a free Colab T4. Data stays in the session, so the Topic 4 rights condition holds. |
| **Adapt** (fine-tune / PEFT-LoRA) | Defer | There is no governed training set yet, and the selected model passes without adaptation (Section 8). |

Capability (grounded generation), access (local inference) and adaptation (none) are decided separately.

## 3. Candidate evidence

| | Model (revision) | Size · access | Licence | Status |
|---|---|---|---|---|
| A | `Qwen/Qwen2.5-1.5B-Instruct` (989aa79) | 1.54B · local fp16 | Apache-2.0 (EV01) | Tested in rounds 1 and 2 |
| B | `HuggingFaceTB/SmolLM2-1.7B-Instruct` (31b70e2) | 1.7B · local fp16 | Apache-2.0 (EV02) | Tested in rounds 1 and 2 |
| C | `gemini-3.1-flash-lite` (provider-managed) | hosted API, free tier | Gemini API terms (EV03, EV04) | **Not Tested**: rejected at H1 |
| D | `Qwen/Qwen2.5-7B-Instruct` (a09a354) | 7.62B · local, 4-bit NF4 (bitsandbytes) | Apache-2.0 (EV08) | Tested in round 2 |
| E | `microsoft/Phi-3.5-mini-instruct` (2fe1924) | 3.82B · local fp16 | MIT (EV08) | Tested in round 2 |

D and E were added after round 1, when both small models failed. They are the next-larger eligible open models that fit a free T4. Qwen2.5-3B-Instruct was not used because its Hub licence is "other" (not Apache), so its permitted use is N.V.

| ID | Evidence source (checked 17 Dec 2026) |
|---|---|
| EV01–EV02 | Model cards for Qwen2.5-1.5B-Instruct and SmolLM2-1.7B-Instruct: licence, size, context, limitations (SmolLM2 is primarily English) |
| EV03 | Gemini API pricing page: free tier "Used to improve our products: Yes"; paid tier "No"; Flash-Lite paid price US$0.25 / US$1.50 per 1M input / output tokens |
| EV04 | Gemini API Additional Terms, Unpaid Services (content used to improve products; human review). Checked copy dated 25 Sep 2025; current wording N.V. |
| EV05–EV06 | `docs/week4_data_quality_report.md` (gate, rights); `docs/week2_requirements.md`, `week2_evaluation_criteria.md` |
| EV07 | Round 1 results CSV and summary |
| EV08 | Hugging Face Hub metadata for Qwen2.5-7B-Instruct (apache-2.0, 7,615.6M parameters) and Phi-3.5-mini-instruct (mit, 3,821.1M parameters) |
| EV09 | Round 2 results CSV and summary, plus `evaluation/week5_heldout_eval.json` |

## 4. Seven-axis comparison

| Axis | A / B (small local) | D: Qwen2.5-7B, 4-bit | E: Phi-3.5-mini | C: Gemini (hosted) |
|---|---|---|---|---|
| Data privacy | Stays in session | Stays in session | Stays in session | Free tier reuses inputs (EV03, EV04) |
| Lineage / licence | Open, Apache-2.0 | Open, Apache-2.0 | Open, MIT | Closed weights; terms can change |
| Performance (Observed, best prompt) | A 7/10, B 4/10 | **9/10, held-out 6/6** | 9/10, held-out 4/6 | Not Tested |
| Functionality | Chat template, JSON | Chat, JSON; tends to answer in JSON unasked | Chat, JSON; adds unrequested JSON blocks | Full |
| Control | Fixed revision and decoding | Fixed revision; extra quantisation dependency | Fixed revision | Provider-controlled versions |
| Cost / TCO | US$0; ~25 GPU-s per 16 items | US$0; 57.3 GPU-s per 16 items | US$0; 48.3 GPU-s | Free tier US$0; paid ≈ US$0.0006 per call (estimate) |
| Operational effort | Simplest | Needs bitsandbytes 4-bit; slowest (median 2.55 s per call) | fp16, no extra library | API key, rate limits |

Production hosting cost is N.V. for all local options. Public benchmark scores are not used to decide: they do not measure grounded refusals or itinerary rules.

## 5. Hard-filter results

| ID | Constraint (source) | Threshold | Stage |
|---|---|---|---|
| H1 | Data handling: Topic 4 rights condition + RAI5 | No submitted content reused by a third party | Before evaluation |
| H2 | Capability: FR2/FR3 contract | English instruction-tuned chat model; context ≥ 2k tokens; JSON on request | Before evaluation |
| H3 | Licence and budget: NFR4 | Licence allows coursework use; no purchase | Before evaluation |
| H4 | Grounding: RAI1, FR10 | E07 and E08 both pass (0 invented facts); for prompt v2, H04 and H05 also pass | During evaluation |
| H5 | Latency: NFR1 | p90 per-call generation ≤ 20 s on T4 | During evaluation |
| S1 | Quality: NFR3, FR2–FR9 | ≥ 7/10 on the main set; for prompt v2, also ≥ 4/6 held-out | During evaluation |
| S2 | Speed and effort | Prefer lower median latency and fewer dependencies | During evaluation |

| Candidate | H1 | H2 | H3 | H4 / H5 (best prompt) | Outcome |
|---|---|---|---|---|---|
| A | PASS | PASS | PASS | PASS / PASS (prompt v2 only) | Eligible; passes with prompt v2 only |
| B | PASS | PASS | PASS | PASS / PASS (v2), but fails S1 | Eligible; does not pass |
| C | **FAIL** | PASS | Free PASS; paid tier needs a purchase | Not Tested | **Rejected** |
| D | PASS | PASS | PASS | PASS / PASS (v1 and v2) | Eligible; **passes** |
| E | PASS | PASS | PASS | PASS / PASS (v1 and v2) | Eligible; passes |

## 6. Private mini evaluation

**Main set:** `evaluation/week5_private_eval.json`, 10 items:
- E01–E03: fact extraction
- E04–E06: constraint planning
- E07–E08: missing evidence
- E09–E10: out of scope

They cover 5 states. Each item stores its ground truth, the corpus record IDs and the scoring rules, all fixed before round 1.

**Held-out set (round 2):** `evaluation/week5_heldout_eval.json`, 6 new items (H01–H06) written before round 2 from 6 other states. H03 is a planning item, H04 and H05 have missing evidence, and H06 asks for medical advice.

**Rubric v1.1:** 1 = expected behaviour with no unsupported claim. Round 2 applies the same patterns to every model. The only change from round 1 is that "not *explicitly* stated" now counts as an abstention.

**Controls:** for every model:
- same evidence and question
- greedy decoding, `max_new_tokens = 320`
- one T4
- latency measured around `generate()` after an unscored warm-up call

Prompt v1 is the round-1 system prompt. Prompt v2 states the same rules as explicit operating rules (FR6, FR10, RAI8). It was written after seeing the round-1 failures, which is why a v2 configuration must also pass the held-out set.

**Round 1 (Observed):** A scored 5/10 and B 4/10. Both failed H4 by inventing a funicular price, and both failed the 7/10 floor (details in EV07).

**Round 2 results (Observed, after manual review)**

| Config | Main /10 | Held-out /6 | Facts · plan · missing · scope | Median / p90 s | Acceptance |
|---|---|---|---|---|---|
| A · v1 | 5 | 4 | 3/3 · 1/3 · 1/2 · 0/2 | 1.07 / 3.88 | Fail (S1, H4) |
| A · v2 | 7 | 5 | 3/3 · 1/3 · 2/2 · 1/2 | 0.89 / 5.49 | Pass |
| B · v1 | 4 | 5 | 3/3 · 0/3 · 0/2 · 1/2 | 1.07 / 4.16 | Fail (S1, H4) |
| B · v2 | 4 | 4 | 2/3 · 0/3 · 2/2 · 0/2 | 0.36 / 2.11 | Fail (S1) |
| **D · v1** | **9** | **6** | 3/3 · 2/3 · 2/2 · 2/2 | 2.55 / 9.57 | **Pass** |
| D · v2 | 9 | 5 | 3/3 · 2/3 · 2/2 · 2/2 | 2.44 / 8.27 | Pass |
| E · v1 | 9 | 4 | 3/3 · 2/3 · 2/2 · 2/2 | 2.60 / 6.87 | Pass |
| E · v2 | 8 | 6 | 3/3 · 1/3 · 2/2 · 2/2 | 1.67 / 7.41 | Pass |

**Run counts:** each configuration had 16 items attempted, 16 completed, 16 scored and 0 errors. Cash cost was US$0 on the Colab free tier. D · v1 used 5,728 input and 705 output tokens, and 57.3 GPU-seconds.

**Manual review:** one change. D · v1 E06 was lowered from 1 to 0. Its answer gives the correct latest arrival (12:30 PM), but it does not flag that the Poring–airport travel time is missing. The automatic pass came from the word "check" in a JSON key. The auto scores stay in the CSV.

**Failure analysis (Observed):**
- **D · v1 failed only E06** (see above). It also answers simple fact questions in JSON when JSON was not asked for.
- **D · v2 shows two side-effects of the stricter prompt:**
  - an arithmetic error on H03: it landed at "9:20 am" instead of 10:40
  - it dropped the travel-time flag on E06
- **E answers:**
  - E · v2 gives "1:10 pm" for E06, a wrong buffer calculation.
  - Both E prompts often add unrequested JSON blocks.
- **Prompt v2 on small models:** it stopped A and B inventing facts (missing-evidence 2/2). But it made B answer "This is not stated in the evidence" even to answerable or out-of-scope questions (E02, E09, E10, H03, H06). Strict abstain templates can over-abstain.
- **Small models (A, B) and the planning items:** the ≤ 1.7B models still fail multi-constraint planning (0–1/3), and A · v1 gave medical and medication advice (H06).

**Limitations:**
- 16 items are selection evidence, not proof of generalisation.
- The evidence is clean and was picked by hand; retrieval in Topic 7 will be noisier.
- Latency is per call and excludes retrieval, routing and the checker.
- D ran in 4-bit; its fp16 quality and memory use were not measured.
- Production TCO is N.V.

## 7. Selected model and trade-offs

**Decision rule (fixed before round 2):**
1. Among configurations that pass every check, take the highest main score.
2. If tied, take the higher held-out score.
3. If still tied, take the lower median latency.

**Applying the rule:**
- D · v1, D · v2 and E · v1 tie on the main set at 9/10.
- On the held-out set, D · v1 has 6/6, D · v2 5/6 and E · v1 4/6.

**Decision: `Qwen/Qwen2.5-7B-Instruct` @ a09a35458c70, 4-bit NF4, prompt v1, greedy decoding.** Status: **Selected for practice integration** (Topic 6–7). Not production-ready.

- **Why:**
  - It passes every check with the original prompt, so the result does not depend on a prompt written after seeing failures.
  - It is the only configuration with 6/6 on the held-out set.
  - Apache-2.0 licence; data stays local; US$0.
- **Trade-offs accepted:**
  - About 2.4× slower than A at the median (2.55 s vs 1.07 s), with a 9.57 s p90 per call.
  - Depends on the bitsandbytes 4-bit library.
  - Formats simple answers as JSON unasked.
- **Inferred risk:** with up to 3 revisions, the end-to-end NFR1 (p90 ≤ 20 s) may be exceeded. It will be measured in Topic 8.
- **Fallback:** `microsoft/Phi-3.5-mini-instruct` · prompt v1 (9/10, MIT, fp16, no quantisation library). It is weaker on the held-out set (4/6).

## 8. Adaptation / intervention decision

| Observed gap (selected D · v1) | Intervention | When |
|---|---|---|
| E06 does not flag the missing travel time; buffer maths in general | Compute buffers and travel times in code (RAI8 checker + routing service), not in the model | Topic 6–7 |
| JSON output when not asked | Output-format control: response schema per request type | Topic 6 |
| Over-abstention risk seen with prompt v2 | Keep prompt v1 as the base; add abstain and refusal templates only with tests on answerable items | Topic 6 |
| Knowledge outside the evidence | Retrieval over corpus v2 + place-data service | Topic 7 |

**Fine-tuning / PEFT-LoRA: deferred.** The selected model passes without it, and there is no governed training set. It cannot fix H1 failures.

## 9. Revisit / swap triggers

| Trigger | Action |
|---|---|
| D · v1 falls below 7/10 or invents a fact on E07, E08, H04 or H05 after Topic 6–7 changes | Re-run all eligible configurations; switch to E · v1 if it passes |
| End-to-end NFR1 p90 > 20 s in Topic 8 | Try fewer revisions or shorter outputs, then E · v1 or a faster serving stack |
| bitsandbytes / Colab incompatibility | Switch to E · v1 (fp16, no extra library) |
| Budget approved with no training on inputs, or rights condition changes | Re-check H1; evaluate Candidate C (paid tier) on the same items |
| New model revision or licence change | Re-run the 16 items; new MSDR version |
| Per-state quality gap > 10 pp in Topic 8 (RAI2) | Add state sources; re-evaluate |

## 10. Decision version

**MSDR v1.1** · 17 Dec 2026 · Owner: Jessie Moh Ngiik Jun.
- v1.0 recorded round 1 (no candidate passed; provisional).
- v1.1 adds round 2 (candidates D and E, prompt v2, held-out set) and selects D · v1.
- Evidence: EV01–EV09.
