# Silver: matched historical preservation benchmark

Ten paired random initial sets (seeds 42–51), five measured boreholes per set, IVR and MI, one acquisition at a time. All 20 historical boreholes belong to the acquisition pool; unlike the original simulation, no independent held-out test is reserved. The archived 20-hole reference and its fixed kernel are used only for retrospective evaluation on the same 720-point grid. The selector fits its own kernel from only the initial five known holes, then conditions as measurements are revealed.

| Method | Minimum | Mean | Maximum | Matched certified 15 | Mean total metres |
|---|---:|---:|---:|---:|---:|
| Exact existing-campaign reference | 15 | 15 | 15 | Certified | 1800 |
| IVR | 15 | 16.5 | 20 | 3/10 | 1980 |
| MI | 15 | 15.8 | 19 | 5/10 | 1896 |

No path passed all six constraints below 15. Every path passed by 20. On these seeds MI was closer to the certified cardinality on average (0.8 additional holes vs 1.5). This is a descriptive comparison on one dataset, not proof MI is generally superior. The 80% acquisition-variance target was reached in 7/10 runs per method, at 8–12 holes for IVR and 8–11 for MI. None of those target-crossing subsets passed all six preservation criteria.

A few initial-only GP fits reached kernel hyperparameter bounds (scikit-learn convergence warnings). Results retain those fits without post-hoc tuning or dropping seeds. The reference evaluator reuses the archived log hyperparameters and verifies the certified subset metrics before replay.

Do not interpret the historical first-pass count as a prospective stopping rule or independent validation of the acquisition GP. The full reference is unavailable in a truly new field. Preserve the original 80% mode and withheld-hole validation for that separate problem.
