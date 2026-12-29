# Overturn — Risk Register

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Unforeseen defeaters missed by compiler | Medium–High | High | Non-hit random auditing + human feedback + labeled benchmark |
| Alert fatigue from low precision | Medium | High | Authority/temporal/scope checks, verdict severity ranking, dedup & per-doc caps |
| Small/deterministic verifier misreads subtle exceptions | High | Medium | Always display original claim + new passage + confidence; human-in-the-loop approval |
| Synthetic benchmark favors proposed method | High | High | Clearly labeled synthetic; must re-validate on external human-labeled datasets |
| Machine RAM constraints (8 GB) | High | Medium | CPU-friendly `lightweight_demo` default; Ollama optional on 16–32 GB machines |
| Fast-moving prior art | Medium | Medium | Re-check literature (SIGIR/ECIR/ACL/arXiv/patents) before any publication |
