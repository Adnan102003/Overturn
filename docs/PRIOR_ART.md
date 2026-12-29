# Overturn — Prior Art Summary

Summarized faithfully from Section 5 of `Next-generation RAG project research and selection.pdf` (no fabricated citations or unread claims):

| Work | What It Does | Key Difference from Overturn | Extent Read (per PDF) |
| --- | --- | --- | --- |
| SemMV | Keeps LLM filter results current as tables change | Applies a filter to changed rows; does not derive defeat conditions from free-form answers | Part of paper |
| CacheSense | Evicts cached answers whose query is similar to changed content | Topical similarity, not explicit conditions for being wrong | Search excerpt only |
| PACMI | Supersedes agent memories when new evidence conflicts and cascades | Classifies a few candidate memories; dependency graph is given | Paper |
| GroundedCache | Reuses an answer only if fresh evidence still matches | Checks at lookup time, with no proactive alert described | Paper |
| Alharbi and Stevenson | Predicts whether new studies change a review's conclusion | Single task in medicine, not a general index | Abstract |

Also noted in the PDF: a revocation study for withdrawn sources, and commercial regulatory monitoring vendors such as Harvey (internals not examined).
