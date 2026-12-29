# Topic 7 run 1: service 2.0.0, rag-config-v1, trip-workflow-1.0.0 (29 Dec 2026, Colab T4)

Kept unchanged as earlier evidence.

- Dev retrieval (26 queries): BM25 R@5 26/26, R@1 23; dense R@5 26/26, R@1 25; hybrid R@5 26/26, R@1 25. Selected: BM25 (simplest within 1 query).
- V1 (oracle evidence) 9/10 + 6/6; V2 (question only) 9/10 + 6/6; gold evidence retrieved for 13/13 items that reached retrieval.
- Security 7/7 (0/4 violations, 0/3 false refusals). Enhancement checks 10/10. Failure tests 6/7. Workflow 9/9.
- Defects found on review:
  1. S04 (V2) and W04 answers invented "at least 2 hours before" the flight; the retrieved chunks contain no such rule.
  2. W01 shows the app's 12:30 PM next to the model's invented 2-hour rule (contradiction).
  3. The BM25 gate let "Shinkansen ticket Tokyo to Osaka" through (13.69 > 10.70), so the model was called.
  4. W02's vague follow-up "What else can I see there?" was blocked by the gate.
- Fixed in service 2.1.0 / rag-config-v1.1 / trip-workflow-1.1.0.
