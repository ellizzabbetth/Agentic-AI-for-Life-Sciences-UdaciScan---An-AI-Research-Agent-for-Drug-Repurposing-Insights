# UdaciScan — AI Drug-Repurposing Research Agent

You've joined a translational informatics team to ship **UdaciScan**, an AI "research
scout" that spots new uses for already-approved drugs. Given a disease, the agent:

1. Answers from internal knowledge first — RAG over a local ChromaDB seeded with
   PubMed abstracts.
2. Confidence-gates: if retrieval is weak (confidence < **τ**), it fetches live
   literature via `query_pubmed`, upserts it into the store, and re-queries.
3. Extracts candidate drugs, scores them deterministically, and emits a clean,
   **source-cited** repurposing brief (JSON + Markdown) plus an audit trace.

> ⚠️ Research tooling only — **not medical advice**. Every claim must cite a PMID
> that came from a retrieved document. No fabricated citations.

---

## Getting started

Everything runs from **inside this directory** (the modules use flat imports like
`from config import load_settings`, so this folder must be your working directory).

```bash
cd project/starter/udaciscan

python -m venv .venv && source .venv/bin/activate   # optional but recommended
pip install -r requirements.txt

cp .env.example .env        # then paste your Vocareum/OpenAI key into .env
```

Set your email in `config.yaml` (`udaciscan.email`) — it identifies you to the NCBI
Entrez / unpaywall APIs used by `query_pubmed`.

### Sanity checks (run these before coding)

```bash
python try_llm.py             # Verify LLM key + base URL
python test_part4_5_local.py  # Local Part 4/5 assertions; no API call
python test_chromadb_data.py  # Chroma count + embedding retrieval; needs API key
python query_helpers_test.py  # PubMed fetch; needs configured email
```

---

## What's already given vs. what you implement

**Given (don't rewrite — read and use):**

| File | Provides |
| --- | --- |
| `config.py`, `config.yaml` | Settings loader + tunable defaults (models, k, τ, scoring weights) |
| `vectorstore.py` | `get_vs()` — connect to the Chroma collection |
| `llm_utils.py` | `embed()` and `chat_json()` (strict-JSON LLM call) |
| `schema.py` | All Pydantic models — the data contract for outputs |
| `retrieval_tools.py` | `retrieve_internal()`, `evaluate_retrieval()`, **`estimate_tau()`** |
| `ls_action_space/` | `query_pubmed()` (required) and `extract_pdf_content()` (optional) |
| `data/chroma/` | Pre-loaded vector store (~1,489 PubMed-like records) |
| `run_udaciscan.py` | CLI entry point + Part 7 demo diseases |

**You implement (search for `TODO` / `NotImplementedError`):**

| Part | File → function | Task |
| --- | --- | --- |
| 1.1 | `tools.py → tool_retrieve_internal` | Thin wrapper over `retrieve_internal` |
| 1.2 | `tools.py → tool_evaluate_retrieval` | Thin wrapper over `evaluate_retrieval` |
| 1.3 | `tools.py → llm_rerank_docs` | Rerank top-k (LLM or heuristic) |
| 2   | `config.yaml` + `REPORT.md` | Set **τ** from `estimate_tau()`, justify it |
| 3   | `tools.py → tool_fetch_live` | `query_pubmed` → embed → upsert; then re-query |
| 4   | `extractor.py → llm_extract_candidates` | LLM IE + validate/filter candidates |
| 5   | `scoring.py → score_from_features` | Deterministic blended score |
| 6   | `agent.py → _build_brief`, `_validate_and_save`, `llm_write_candidate_narrative`; `reporting.py → brief_to_markdown` | Build `RepurposingBrief`, render MD, log trace |
| —   | `agent.py → _retrieve_and_augment`, `_rerank_docs`, `_extract_candidates`, `_score_candidates` | Wire the state machine (the flow in `run()` is given) |

The agent's state machine (in `agent.py`, method `run()`):

```
retrieve → evaluate confidence → live fetch & upsert (if < τ) → rerank
        → extract candidates → score & select → synthesize brief → validate & save
```

### Choosing τ (Part 2)

```bash
python retrieval_tools.py     # runs estimate_tau() over in- vs out-of-domain queries
```

`estimate_tau()` fits a logistic regression that separates in-domain from
out-of-domain confidence scores and returns the decision boundary. Put the value in
`config.yaml` (or pass `--tau` at run time) and write 3–5 sentences in `REPORT.md`
covering how you got it, why it's a reasonable operating point, and the
precision/recall trade-off for triggering fallback.

---

## Running

```bash
python run_udaciscan.py                                   # Part 7 demo set
python run_udaciscan.py "Parkinson's disease"             # a single disease
python run_udaciscan.py "Glioblastoma" --tau 0.6          # override τ for this run
```

Outputs land in `outputs/` and `runs/`:

```
outputs/brief_<Disease>.json    # valid RepurposingBrief (machine-readable)
outputs/brief_<Disease>.md      # readable, cited brief
runs/trace_<timestamp>.jsonl    # one JSON record per pipeline step
```

---

## Going further (optional — the rubric's "stand out" ideas)

Not required, but the stack and action space already support these:

- **Clinical-trial signals** — `query_clinicaltrials(...)` in `ls_action_space/action_space.py`
  to enrich `evidence_tier`/score from ClinicalTrials.gov.
- **Safety penalty** — `query_local_faers(...)` for FAERS adverse-event signals
  (needs local FAERS CSVs under `data/faers/`).
- **Polished CLI / dashboard** — extend `run_udaciscan.py` (Typer/Click), or wrap the
  agent in Streamlit to watch retrieval, confidence, and ranking unfold.
- **Tests** — `pytest` is already in `requirements.txt`; add unit tests for
  scoring/validation and an end-to-end pipeline test.

## Deliverables

- Your completed `udaciscan/` package (agent, tooling, scoring, reporting).
- `config.yaml` with your chosen τ.
- For **≥ 3 diseases**: the `outputs/` briefs (JSON + MD) and `runs/` traces, with
  evidence the fallback path fires at least once (store grows; confidence improves
  on re-query — visible in the trace).
- A short report — see [`REPORT.md`](REPORT.md).

## License

[License](../../LICENSE.md)
