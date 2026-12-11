# UdaciScan Report

## 1. Overview

UdaciScan retrieves PubMed abstracts from a local Chroma store (about 1,500 chunks) and scores retrieval confidence. If confidence falls below τ, it fetches live PubMed records, upserts them and re-queries. It then reranks the documents, extracts candidate drugs with an LLM under entity and PMID validation, scores them deterministically and writes a cited brief (JSON and Markdown). Every step is logged to `runs/trace_<timestamp>.jsonl`.

## 2. Confidence threshold (τ)

I ran `estimate_tau()` from `retrieval_tools.py` on a mixed query set: "Parkinson's disease" as the in-domain query and "Ehlers-Danlos" as the out-of-domain query. In-domain confidence averaged 0.688 (minimum 0.665) and out-of-domain confidence averaged 0.626 (maximum 0.655). The tool suggested τ ≈ 0.659, which I use in `config.yaml`. This is a reasonable operating point because it falls in the narrow gap between the lowest in-domain score and the highest out-of-domain score, so it separates the two observed classes. The margin is only about 0.005 to 0.01, and the sample is one query per class, so τ is a starting point rather than a calibrated threshold. The trade-off is precision versus recall for the fallback. A higher τ triggers live PubMed fetches more often, which improves recall at the cost of latency and API calls. A lower τ trusts the local store more and risks answering from weak evidence on out-of-domain queries.

## 3. Scoring

`score_from_features` (`scoring.py`) is pure and deterministic, with no LLM calls and no randomness. All weights come from `config.yaml`.

| Config key | Values |
|---|---|
| `evidence_weights` | phase-3 1.0, phase-2 0.7, phase-1 0.4, preclinical 0.2 |
| `model_weights` | human 1.0, animal 0.6, in_vitro 0.3 |
| `outcome_weights` | benefit 1.0, mixed 0.5, no_effect 0.1, harm -0.5 |
| `weights` (blend) | tier 0.30, quality 0.25, mechanism 0.20, volume 0.15, confidence 0.10 |
| `bonus` | +0.2 for human benefit at phase-2 or higher |

- **tier:** the normalized evidence-tier weight.
- **quality:** model weight × outcome weight per context, averaged over the candidate's contexts. All three tables are min-max normalized to [0, 1], so harm contributes 0 and does not go negative.
- **mechanism:** distinct mechanism terms, saturating at 5.
- **volume:** `log1p(#PMIDs) / log1p(10)`, so returns diminish.
- **confidence:** the extractor's confidence, clamped to [0, 1].
- **Blend:** a weighted average divided by the sum of the weights, so the base score lies in [0, 1]. The bonus is added afterwards, then the result is clamped to [0, 1] and rounded to 6 decimals.
- **Tie-breaking:** score, then number of supporting PMIDs, then drug name (A–Z), so ordering never depends on input order.

## 4. Results (τ = 0.659)

| Disease | Retrieval confidence | Fallback | Candidates in brief | Top candidate (score) |
|---|---|---|---|---|
| Parkinson's disease | 0.676 | not triggered | 1 | Metformin (0.841) |
| NASH | 0.693 | not triggered | 4 | Disulfiram (0.213) |
| Glioblastoma | 0.685 | not triggered | 4 | Metformin (0.426) |

Briefs are in `outputs/brief_<Disease>.json` and `.md`, and traces are in `runs/`.

## 5. Fallback demonstration

The normal demo diseases all scored above the configured threshold, so I tested the actual agent fallback with the out-of-domain query **Cystic Fibrosis**. The test used the configured `tau = 0.659`, `k = 12`, `live_fetch_n = 25`, and `max_attempts = 1`. To keep the production database unchanged during this test, I redirected the agent, tool, and retrieval modules to an isolated copy of the Chroma database.

The agent's `_retrieve_and_augment()` method ran the normal retrieve → evaluate → live-fetch → re-query sequence. Its trace was:

| Step | Result |
|---|---|
| `retrieve` | 12 documents |
| `evaluate` | confidence 0.6323; below τ = 0.659 |
| `live_fetch` | requested 25 records; 25 newly added |
| `requery` | 12 documents; confidence increased from 0.6323 to 0.6538 |

Confidence increased by **0.0215**. The final score remained 0.0052 below τ. The configured maximum of one attempt was reached, so the agent did not fetch again.

### Top-12 retrieval before and after live fetch

Before the fetch, all 12 results came from the seed collection, with 9 distinct PMIDs:

| Rank | PMID | Year | Source |
|---:|---:|---:|---|
| 1 | 40806500 | 2025 | seed |
| 2 | 33826640 | 2021 | seed |
| 3 | 36188759 | 2021 | seed |
| 4 | 40806500 | 2025 | seed |
| 5 | 37540140 | 2023 | seed |
| 6 | 33826640 | 2021 | seed |
| 7 | 39948102 | 2025 | seed |
| 8 | 39350121 | 2024 | seed |
| 9 | 40049575 | 2025 | seed |
| 10 | 36422990 | 2023 | seed |
| 11 | 36422990 | 2023 | seed |
| 12 | 40554265 | 2025 | seed |

After the fetch, 9 of the 12 results were new live PubMed records, and all 12 PMIDs were distinct:

| Rank | PMID | Year | Source |
|---:|---:|---:|---|
| 1 | 43166928 | 2026 | pubmed_live |
| 2 | 43164140 | 2026 | pubmed_live |
| 3 | 43164639 | 2026 | pubmed_live |
| 4 | 43163910 | 2026 | pubmed_live |
| 5 | 43160786 | 2026 | pubmed_live |
| 6 | 40806500 | 2025 | seed |
| 7 | 43154505 | 2026 | pubmed_live |
| 8 | 43160449 | 2026 | pubmed_live |
| 9 | 33826640 | 2021 | seed |
| 10 | 36188759 | 2021 | seed |
| 11 | 43157394 | 2026 | pubmed_live |
| 12 | 43165129 | 2026 | pubmed_live |

This demonstrates that live PubMed retrieval changed the actual top-k results and improved the retrieval confidence for an out-of-domain query. It also illustrates a limitation: a higher confidence score does not establish clinical relevance or guarantee that the threshold has been met. The fallback currently searches using the disease name alone; query expansion and additional evaluation would be useful future improvements.

An earlier forced NASH fallback (`runs/FALLBACK_NASH_tau0.9.jsonl`) added 25 records but left confidence unchanged at 0.6928 and did not change the top 12. The Cystic Fibrosis test is the stronger demonstration because it shows fresh records entering the retrieved results and a measurable confidence improvement.

## 6. Citation guardrail

During extraction, candidate and context PMIDs are filtered against the retrieved cache, and candidates left with no valid PMID are dropped. Before saving, `_validate_and_save` re-checks every citation in the brief and rejects the brief with an error if any PMID is outside the cache. The outcome is recorded in the trace as `citation_guardrail`:

| Disease | Citations verified | Rejected |
|---|---|---|
| Parkinson's disease | 1 | 0 |
| NASH | 4 | 0 |
| Glioblastoma | 5 | 0 |

The entity filter accepts only `single_agent`/`single` and `fixed_dose_combo`/`combo` entity types. It checks both the supplied and normalized names, rejecting generic therapy or platform terms and class-name patterns. This is a name-based heuristic, not a guarantee of pharmacological identity.
