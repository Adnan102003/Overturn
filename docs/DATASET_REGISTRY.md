# Overturn — Dataset Registry

| Dataset | Purpose | Status in This Workspace | License / Validation |
| --- | --- | --- | --- |
| `overturn_indirect_v1` (Synthetic) | 200 affected + 200 unaffected Qs, 2,000 incoming docs, >=100 indirect defeat cases (`EXCEPTION`, `SCOPE_CHANGE`, `NEW_LIST_MEMBER`, `COUNTEREXAMPLE`, `NEW_VALUE`, hard negatives, unrelated noise) | **Generated locally & frozen** via `research/datasets/generator.py` | MIT / **Synthetic, NOT human-validated** |
| `overturn_smoke_v1` (Synthetic) | 40 affected + 40 unaffected Qs, 240 incoming docs for fast CI & smoke verification | **Frozen** (`checksum=311a2a8a2444f95f`) | MIT / **Synthetic, NOT human-validated** |
| `overturn_challenge_v2` (Synthetic Challenge) | Unseen templates, zero cohort/unit IDs, multi-sentence circulars, authority/jurisdiction conflicts | **Frozen** (`checksum=bbeffbc650be6008`) | MIT / **Synthetic, NOT human-validated** |
| `overturn_challenge_v3` (Synthetic Challenge) | 30 Qs / 360 incoming docs / 25 indirect cases across clinical, ethics, rebates, warehouse, KYC, warranty | **Frozen** (`checksum=e86d7bfef8e3e624`) | MIT / **Synthetic, NOT human-validated** |
| **FEVER** (Fact Extraction and VERification) | Claim verification against Wikipedia evidence (`Supported`, `Refuted`, `NotEnoughInfo`) | **Not downloaded** (candidate external validation dataset) | **CC BY-SA 3.0** (Wikipedia policy; baseline code Apache-2.0) |
| **VitaminC** | Contrastive fact verification over Wikipedia edit histories (factual revisions over time) | **Not downloaded** (strongest external fit for Overturn invalidation!) | **CC BY-SA 3.0** |
| **ContractNLI** | Document-level NLI over NDAs/legal contracts (`entailed`, `contradicted`, `not mentioned`) with evidence spans | **Not downloaded** (strongest external fit for policy/contract clauses!) | **CC BY 4.0** (official Stanford NLP release) |
| HoH | Outdated vs current facts (versioned replacement without deleting old) | **Not downloaded** (requires separate license verification) | Unverified |
| StreamingQA | Dated news stream QA | **Not downloaded** (requires separate license verification) | Unverified |
| TimelyQABench | Successive regulation amendments | **Not downloaded** (availability & license not verified) | Unverified |
