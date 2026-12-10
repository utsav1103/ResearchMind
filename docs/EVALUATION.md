# Evaluation

Run `python -m app.research.evaluate` from the backend with its virtual environment. The versioned fixture contains five original synthetic passages, four labeled retrieval questions, and one out-of-domain question. It runs the portable lexical ranking and the server-side quote and numeric verifier.

| Metric | Synthetic result |
|---|---:|
| Recall@3 | 1.00 |
| MRR@3 | 1.00 |
| nDCG@3 | 1.00 |
| Out-of-domain abstention | 1 of 1 |
| Contradictory numeric claim rejected | 1 of 1 |

This small fixture checks regressions. It cannot establish model faithfulness or general retrieval quality. The API integration tests cover an exact citation, invalid source rejection, numeric mismatch rejection, denied cross-workspace access, job approval and cancellation, and Markdown/PDF export. Those tests replace the remote model response with a deterministic fixture. Live dense-versus-hybrid comparisons and judgment of semantic support require an indexed, labeled corpus and running provider services.

The verifier confirms an exact passage belongs to a current authorized chunk and checks that literal numbers in the claim appear in its quote. It does not prove semantic entailment. Research reports present the cited passages for review.
