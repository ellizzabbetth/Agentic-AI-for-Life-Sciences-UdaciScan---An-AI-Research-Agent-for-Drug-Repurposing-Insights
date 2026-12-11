# Drug Repurposing Brief: NASH

*Run date: 2026-12-11*

## Method
Retrieved abstracts from a local PubMed vector store, fetched live PubMed records when retrieval confidence fell below tau, reranked, extracted candidates with an LLM under PMID and entity validation, then scored them deterministically (tier, model x outcome, mechanism, volume, confidence).

## Ranked candidates

### 1. Disulfiram
- **Score:** 0.213
- **Evidence level:** preclinical
- **Mechanism hypothesis:** Disulfiram ameliorates NASH by modulating gut microbiota and bile acid metabolism.
- **Rationale:** NASH is linked with the gut-liver axis, and DSF's effects are dependent on gut microbiota.
- **Citations:**
  - [PMID:36369291](https://pubmed.ncbi.nlm.nih.gov/36369291/) (2022) Disulfiram ameliorates nonalcoholic steatohepatitis by modulating the gut microbiota and bile acid metabolism.

### 2. Niclosamide ethanolamine
- **Score:** 0.213
- **Evidence level:** preclinical
- **Mechanism hypothesis:** Niclosamide ethanolamine has potential therapeutic effects for NASH.
- **Rationale:** It is used for clinical applications.
- **Citations:**
  - [PMID:31035006](https://pubmed.ncbi.nlm.nih.gov/31035006/) (2019) Repositioning of niclosamide ethanolamine (NEN), an anthelmintic drug, for the treatment of lipotoxicity.

### 3. KRX-104130
- **Score:** 0.163
- **Evidence level:** preclinical
- **Mechanism hypothesis:** KRX-104130 may exert its effects by antagonizing MCHR1, leading to reduced hepatic lipid accumulation and liver injury.
- **Rationale:** The protective effect observed suggests KRX-104130 could be a promising therapeutic option for NASH.
- **Citations:**
  - [PMID:35409167](https://pubmed.ncbi.nlm.nih.gov/35409167/) (2022) PubMed record 35409167

### 4. Denosumab
- **Score:** 0.153
- **Evidence level:** preclinical
- **Mechanism hypothesis:** Denosumab inhibits RANKL, which may play a role in the pathogenesis of NASH.
- **Rationale:** There is a need for approved treatments for NASH, and repurposing existing medications like Denosumab could provide a solution.
- **Citations:**
  - [PMID:33208241](https://pubmed.ncbi.nlm.nih.gov/33208241/) (2020) Treatment of nonalcoholic fatty liver disease with an anti-osteoporotic medication: A hypothesis on drug repurposing.

## Limitations
Research hypotheses only, not medical advice; consult qualified clinicians. Evidence comes from abstracts, not full texts. Evidence tiers and context labels are LLM-extracted and may be wrong. Scores use heuristic weights from config.yaml and do not establish efficacy or safety.
