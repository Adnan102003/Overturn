# Overturn — Research Gap

From the primary research reference (`Next-generation RAG project research and selection.pdf`, 28 Dec 2026):

Existing RAG reliability approaches miss indirect invalidation:
1. **Source-change tracking:** Evicting answers when a cited source changes misses additions/circulars that leave cited sources untouched.
2. **Lookup-time verification:** Checking evidence only when a question is asked again fails users who already acted on a stale answer.
3. **Query semantic similarity:** Evicting answers whose question resembles new text misses exceptions worded unlike the question and triggers false alarms.
4. **Top-k entry:** Checking whether new text enters top-k misses decisive passages ranking below the cut.
5. **Full re-evaluation:** Exhaustive in principle, but cost grows as O(|answers| × |new documents|).

**Provisional gap:** No prior work reviewed in the PDF explicitly turns free-form cited RAG answers into **typed defeat conditions** (`NEW_VALUE`, `EXCEPTION`, `SCOPE_CHANGE`, `NEW_LIST_MEMBER`, `COUNTEREXAMPLE`) and reverse-indexes incoming documents against them. Treat this gap as **provisional** — the PDF noted it did not systematically cover patents or IEEE Xplore.
