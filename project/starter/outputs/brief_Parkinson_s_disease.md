# Drug Repurposing Brief: Parkinson's disease

*Run date: 2026-12-11*

## Method
Retrieved abstracts from a local PubMed vector store, fetched live PubMed records when retrieval confidence fell below tau, reranked, extracted candidates with an LLM under PMID and entity validation, then scored them deterministically (tier, model x outcome, mechanism, volume, confidence).

## Ranked candidates

### 1. Metformin
- **Score:** 0.841
- **Evidence level:** phase-2
- **Mechanism hypothesis:** Repurposing diabetes medications like Metformin for Parkinson's disease treatment could provide a multifaceted approach.
- **Rationale:** Using established medications may reduce development time and costs.
- **Citations:**
  - [PMID:40003982](https://pubmed.ncbi.nlm.nih.gov/40003982/) (2025) PubMed record 40003982

## Limitations
Research hypotheses only, not medical advice; consult qualified clinicians. Evidence comes from abstracts, not full texts. Evidence tiers and context labels are LLM-extracted and may be wrong. Scores use heuristic weights from config.yaml and do not establish efficacy or safety.
