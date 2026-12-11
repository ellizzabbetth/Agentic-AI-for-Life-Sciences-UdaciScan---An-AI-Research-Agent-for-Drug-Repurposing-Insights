# Drug Repurposing Brief: Glioblastoma

*Run date: 2026-12-11*

## Method
Retrieved abstracts from a local PubMed vector store, fetched live PubMed records when retrieval confidence fell below tau, reranked, extracted candidates with an LLM under PMID and entity validation, then scored them deterministically (tier, model x outcome, mechanism, volume, confidence).

## Ranked candidates

### 1. Metformin
- **Score:** 0.426
- **Evidence level:** phase-2
- **Mechanism hypothesis:** Metformin may exert anti-angiogenic effects in glioblastoma, targeting aberrant angiogenesis associated with tumor growth.
- **Rationale:** The combination of metformin with standard therapy shows notable improvements in glioblastoma treatment outcomes.
- **Citations:**
  - [PMID:38891882](https://pubmed.ncbi.nlm.nih.gov/38891882/) (2024) Advances in Anti-Cancer Drug Development: Metformin as Anti-Angiogenic Supplemental Treatment for Glioblastoma.
  - [PMID:38914751](https://pubmed.ncbi.nlm.nih.gov/38914751/) (2024) Role of renin angiotensin system inhibitors and metformin in Glioblastoma Therapy: a review.

### 2. Disulfiram
- **Score:** 0.351
- **Evidence level:** phase-2
- **Mechanism hypothesis:** Disulfiram may serve as an adjuvant therapy to enhance glioblastoma treatment efficacy.
- **Rationale:** Current treatments for glioblastoma, like temozolomide, have limited survival rates, necessitating novel therapeutic approaches.
- **Citations:**
  - [PMID:40544306](https://pubmed.ncbi.nlm.nih.gov/40544306/) (2025) A novel approach to enhance glioblastoma multiforme treatment efficacy: non-coding RNA targeted therapy and adjuvant approaches.

### 3. Stiripentol
- **Score:** 0.173
- **Evidence level:** preclinical
- **Mechanism hypothesis:** Stiripentol may be repurposed to target glioblastoma due to its potential effects on tumor proliferation and resistance mechanisms.
- **Rationale:** Current GBM treatments face significant challenges, necessitating the exploration of novel therapies.
- **Citations:**
  - [PMID:36195821](https://pubmed.ncbi.nlm.nih.gov/36195821/) (2022) Repurposing an Antiepileptic Drug for the Treatment of Glioblastoma.

### 4. Trihexyphenidyl
- **Score:** 0.163
- **Evidence level:** preclinical
- **Mechanism hypothesis:** Trihexyphenidyl alters the growth of mesenchymal glioblastoma by targeting muscarinic receptors.
- **Rationale:** It suppresses proliferation and survival of GBM stem cells, particularly in the aggressive mesenchymal subtype.
- **Citations:**
  - [PMID:39386028](https://pubmed.ncbi.nlm.nih.gov/39386028/) (2024) Muscarinic receptor drug trihexyphenidyl can alter growth of mesenchymal glioblastoma <i>in vivo</i>.

## Limitations
Research hypotheses only, not medical advice; consult qualified clinicians. Evidence comes from abstracts, not full texts. Evidence tiers and context labels are LLM-extracted and may be wrong. Scores use heuristic weights from config.yaml and do not establish efficacy or safety.
