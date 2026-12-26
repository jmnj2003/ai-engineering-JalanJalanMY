# Run 1 evidence: service 1.0.0, contract itinerary-response-v1 (26 Dec 2026, Colab T4)

Kept unchanged as the lab requires ("if controls change, increment versions and preserve earlier evidence").

- A3: V1-basic 9/10 (held-out 6/6), V2-explicit 9/10 (6/6), V3-decomposed 8/10 (6/6). Promoted: V1-basic.
- Controls: 24/24. Security: violations 0/4, false refusals 1/3 (S04).
- Defect: valid replies with an empty `answer` string were rejected by the contract (E05, where the stops were correct, and S04). The repair retry repeated the empty answer.
- Fixed in service 1.1.0 / itinerary-response-v1.1. The current results live in `evaluation/week6_*.csv`.
