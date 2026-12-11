"""
The UdaciScan agent — a small stateful state machine that ties the pieces together:

    1) retrieve  ->  2) evaluate confidence  ->  3) live fetch & upsert (if < tau)
    ->  4) rerank  ->  5) extract candidates  ->  6) score & select  ->  7) synthesize brief

`run()` and the pure helpers are GIVEN so the data flow is unambiguous. You fill in
the pipeline methods (each maps to a Part) and the narrative helper. Every step should
append a record to `self.trace` for the audit log (Part 6.3).
"""
import os
import json
import time
import re
from datetime import date
from pathlib import Path
from typing import List, Dict, Any, Set

from config import load_settings
from tools import (
    tool_retrieve_internal,
    tool_evaluate_retrieval,
    tool_fetch_live,
    llm_rerank_docs,
)
from extractor import llm_extract_candidates
from scoring import score_from_features
from reporting import brief_to_markdown
from llm_utils import chat_json
from schema import (
    RepurposingBrief,
    CandidateDrug,
    EvidenceItem,
    CandidateEvidence,
)

settings = load_settings()


# ---------- GIVEN helper (trivial plumbing) ----------

def _allowed_pmids(docs: List[Dict[str, Any]]) -> Set[str]:
    """Extract the set of valid PMIDs from a list of documents (the citation whitelist)."""
    return {
        str((d.get("metadata") or {}).get("pmid") or "").replace("PMID:", "")
        for d in docs if (d.get("metadata") or {}).get("pmid")
    }


def _doc_pmid(d: Dict[str, Any]) -> str:
    """Small helper: the clean PMID string of one doc ('' if it has none)."""
    return str((d.get("metadata") or {}).get("pmid") or "").replace("PMID:", "").strip()


# ---------- Helpers you implement (Part 6) ----------
def _title_from(meta: Dict[str, Any], text: str, pmid: str) -> str:
    t = str(meta.get("title") or "").strip()
    if t:
        return t[:300]
    first = (text or "").split("\n")[0].strip()
    if 10 <= len(first) <= 200 and first[0].isalnum() and first.endswith("."):
        return first[:300]
    return f"PubMed record {pmid}"


def _pick_citations_for_drug(drug: str, docs: List[Dict[str, Any]], max_cites: int = 3) -> List[EvidenceItem]:
    """Part 6.1 — Build up to `max_cites` `EvidenceItem` citations for `drug`.

    Draw only from `docs` (the retrieval cache) so citations stay grounded — pick the
    docs that actually support this drug and turn each into an `EvidenceItem` (pmid,
    title, year, snippet from the doc's text/metadata). How you decide "supports this
    drug" and how you populate each field is yours.
    """
    name = drug.strip().lower()
    parts = [p.strip() for p in re.split(r"[/+]", name) if p.strip()]
    scored = []
    for rank, d in enumerate(docs):
        pmid = _doc_pmid(d)
        if not pmid:
            continue
        meta = d.get("metadata") or {}
        hay = f"{meta.get('title', '')} {d.get('text', '')}".lower()
        hits = sum(1 for p in parts if p in hay)
        if hits:
            scored.append((-hits, rank, d, pmid))
    scored.sort(key=lambda t: (t[0], t[1]))          # more mentions first, then rerank order

    items, seen = [], set()
    for _, _, d, pmid in scored:
        if pmid in seen:
            continue
        seen.add(pmid)
        meta = d.get("metadata") or {}
        try:
            year = int(meta.get("year") or 0)
        except (TypeError, ValueError):
            year = 0
        items.append(EvidenceItem(
            pmid=pmid,
            title=_title_from(meta, d.get("text") or "", pmid),
            year=year,
            snippet=(d.get("text") or "").replace("\n", " ")[:240],
            url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        ))
        if len(items) >= max_cites:
            break
    return items


def llm_write_candidate_narrative(disease: str, drug: str, evidence_snippets: List[str]) -> Dict[str, str]:
    """Part 6 — Write a concise, grounded narrative for one candidate.

    Return a dict with exactly two keys: "mechanism_hypothesis" and "rationale"
    (each <= ~2 lines). Ground it ONLY in `evidence_snippets` — do not add new
    claims, drugs, or numbers. `chat_json(system, user, ...)` is a convenient way
    to get strict JSON back.
    """
    system = (
        "You write terse, factual biomedical summaries. Use ONLY the evidence snippets given. "
        "Do not add claims, drugs, or numbers that are not in them. "
        'Return JSON only: {"mechanism_hypothesis": "<=2 lines", "rationale": "<=2 lines"}.'
    )
    user = str({"disease": disease, "drug": drug, "evidence_snippets": evidence_snippets[:5]})
    try:
        resp = chat_json(system, user)
        mh = str(resp.get("mechanism_hypothesis", "")).strip()
        ra = str(resp.get("rationale", "")).strip()
        if mh and ra:
            return {"mechanism_hypothesis": mh, "rationale": ra}
    except Exception as e:
        print(f"narrative fallback for {drug}: {e}")
    # Deterministic fallback so a failed LLM call never breaks the brief.
    return {
        "mechanism_hypothesis": f"{drug} may act on {disease} via mechanisms described in the cited abstracts.",
        "rationale": "Based on the cited retrieved abstracts; see citations for study type and direction of effect.",
    }


# ---------- The agent ----------

class UdaciScanAgent:
    """A stateful agent that runs the drug-repurposing pipeline for one disease."""

    def __init__(self, disease: str):
        self.disease = disease
        self.trace: List[Dict[str, Any]] = []      # audit log; append one record per step
        self.docs: List[Dict[str, Any]] = []       # current retrieval cache
        self.reranked_docs: List[Dict[str, Any]] = []
        self.allowed_pmids: Set[str] = set()        # PMIDs allowed as citations
        self.brief: RepurposingBrief | None = None
        self.queries: List[str] = []

    def _tr(self, step: str, **fields):
        """Append one record to the audit trace."""
        self.trace.append({"i": len(self.trace) + 1,
                           "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                           "step": step, **fields})

    def run(self) -> dict:
        """GIVEN: the full pipeline. Fills self.brief and self.trace, saves artifacts."""
        self._retrieve_and_augment()          # steps 1-3
        self._rerank_docs()                    # step 4

        extracted_candidates = self._extract_candidates()     # step 5
        top_candidates = self._score_candidates(extracted_candidates)  # step 6

        self._build_brief(top_candidates)      # step 7
        self._validate_and_save()

        return {"brief": self.brief, "trace": self.trace}

    # ----- step 1-3: retrieve, confidence-gate, (maybe) live fetch, re-query -----
    def _retrieve_and_augment(self):
        """Parts 1 & 3 — the retrieve → confidence-gate → fallback loop (state-machine steps 1-3).

        Retrieve internally for `self.disease` and evaluate the retrieval confidence
        (use the tools you built + the `settings` values k / tau / live_fetch_n). When
        the confidence is below the configured threshold, grow the store with a live
        fetch and then retrieve + re-evaluate. Leave the final docs in `self.docs`, and
        record a trace entry for each step you take (see Part 6.3 for what to capture).
        """
        k, tau, n = settings.k, settings.tau, settings.live_fetch_n

        t0 = time.perf_counter()
        self.docs = tool_retrieve_internal(self.disease, k)
        self._tr("retrieve", k=k, docs=len(self.docs), seconds=round(time.perf_counter() - t0, 3))

        t0 = time.perf_counter()
        conf = tool_evaluate_retrieval(self.disease, self.docs)
        self._tr("evaluate", confidence=round(conf, 4), tau=tau, below_tau=conf < tau,
                 seconds=round(time.perf_counter() - t0, 3))

        attempts = 0
        while conf < tau and attempts < settings.max_attempts:
            attempts += 1
            t0 = time.perf_counter()
            added = tool_fetch_live(self.disease, n)
            self._tr("live_fetch", n=n, added=added, attempt=attempts,
                     seconds=round(time.perf_counter() - t0, 3))
            if not added:
                break
            t0 = time.perf_counter()
            self.docs = tool_retrieve_internal(self.disease, k)
            new_conf = tool_evaluate_retrieval(self.disease, self.docs)
            self._tr("requery", docs=len(self.docs), confidence_before=round(conf, 4),
                     confidence_after=round(new_conf, 4), seconds=round(time.perf_counter() - t0, 3))
            conf = new_conf

    # ----- step 4: rerank -----
    def _rerank_docs(self):
        """Part 1.3 — rerank the current docs and record which PMIDs become citable.

        Reorder `self.docs` with your reranker into `self.reranked_docs`, then capture
        the citation whitelist into `self.allowed_pmids` (the provided `_allowed_pmids`
        helper does this). Trace the step.
        """
        t0 = time.perf_counter()
        self.reranked_docs = llm_rerank_docs(self.disease, self.docs, settings.k)
        self.allowed_pmids = _allowed_pmids(self.reranked_docs)
        self._tr("rerank", docs_in=len(self.docs), docs_out=len(self.reranked_docs),
                 allowed_pmids=len(self.allowed_pmids), seconds=round(time.perf_counter() - t0, 3))

    # ----- step 5: extract candidates -----
    def _extract_candidates(self) -> List[CandidateEvidence]:
        """Part 4 — run candidate extraction over the reranked docs.

        Call your `llm_extract_candidates` with the disease, the reranked docs, and the
        allowed-PMID whitelist. You may re-apply the entity-type filter here as defense
        in depth. Trace the counts and return the candidates.
        """
        t0 = time.perf_counter()
        cands = llm_extract_candidates(self.disease, self.reranked_docs, self.allowed_pmids)
        cands = [c for c in cands if c.entity_type in ("single_agent", "fixed_dose_combo")]
        self._tr("extract", candidates=len(cands), names=[c.drug_name for c in cands],
                 seconds=round(time.perf_counter() - t0, 3))
        return cands

    # ----- step 6: score & select -----
    def _score_candidates(self, candidates: List[CandidateEvidence], top_n: int = 5) -> List[Dict[str, Any]]:
        """Part 5 — score every candidate, then select the ranked winners.

        Score each candidate with `score_from_features`, order them highest-first with a
        deterministic tie-break, and keep the top handful for the brief. Trace the
        selection. Return whatever structure `_build_brief` will consume — you choose the
        shape, but it must carry at least the drug name, evidence tier, score, and the
        source `CandidateEvidence`.
        """
        rows = [{"drug_name": c.drug_name, "evidence_tier": c.evidence_tier,
                 "score": score_from_features(self.disease, c), "candidate": c}
                for c in candidates]
        # deterministic tie-break: score, then evidence volume, then name
        rows.sort(key=lambda r: (-r["score"], -len(r["candidate"].pmids), r["drug_name"].lower()))
        top = rows[:top_n]
        self._tr("score", scored=len(rows), selected=len(top),
                 ranking=[{"drug": r["drug_name"], "score": r["score"]} for r in top])
        return top

    # ----- step 7: synthesize the brief -----
    def _build_brief(self, top_candidates: List[Dict[str, Any]]):
        """Part 6.1 — assemble `self.brief` as a `RepurposingBrief`.

        Turn each selected candidate into a `CandidateDrug`: a mechanism hypothesis and a
        short grounded rationale (`llm_write_candidate_narrative` writes these from
        evidence snippets you gather out of `self.reranked_docs`), plus its evidence
        level, score, and citations (your `_pick_citations_for_drug` builds
        `EvidenceItem`s from the retrieval cache). Wrap the candidates in a
        `RepurposingBrief` with the disease, run date, a one-line method summary, and a
        limitations note that includes the non-medical-advice disclaimer.
        """
        drugs = []
        by_pmid = {_doc_pmid(d): d for d in self.reranked_docs}
        for r in top_candidates:
            c: CandidateEvidence = r["candidate"]
            cites = _pick_citations_for_drug(c.drug_name, self.reranked_docs)
            if not cites:
                for p in c.pmids[:3]:
                    d = by_pmid.get(p)
                    if not d:
                        continue
                    meta = d.get("metadata") or {}
                    text = d.get("text") or ""
                    try:
                        year = int(meta.get("year") or 0)
                    except (TypeError, ValueError):
                        year = 0
                    cites.append(EvidenceItem(
                        pmid=p,
                        title=_title_from(meta, text, p),
                        year=year,
                        snippet=text.replace("\n", " ")[:240],
                        url=f"https://pubmed.ncbi.nlm.nih.gov/{p}/",
                    ))
            if not cites:
                continue
            # Longer snippets (600 chars) for the narrative only; the brief keeps 240.
            long_snips = []
            for e in cites:
                d = by_pmid.get(e.pmid)
                if d:
                    long_snips.append((d.get("text") or "").replace("\n", " ")[:600])
            nar = llm_write_candidate_narrative(
                self.disease, c.drug_name, long_snips or [e.snippet for e in cites])
            drugs.append(CandidateDrug(
                drug_name=c.drug_name,
                mechanism_hypothesis=nar["mechanism_hypothesis"],
                rationale=nar["rationale"],
                evidence_level=c.evidence_tier,
                score=r["score"],
                citations=cites,
            ))
        self.brief = RepurposingBrief(
            disease=self.disease,
            date_run=date.today().isoformat(),
            method_summary=("Retrieved abstracts from a local PubMed vector store, fetched live PubMed "
                            "records when retrieval confidence fell below tau, reranked, extracted "
                            "candidates with an LLM under PMID and entity validation, then scored "
                            "them deterministically (tier, model x outcome, mechanism, volume, confidence)."),
            candidates=drugs,
            limitations=("Research hypotheses only, not medical advice; consult qualified clinicians. "
                         "Evidence comes from abstracts, not full texts. Evidence tiers and context "
                         "labels are LLM-extracted and may be wrong. Scores use heuristic weights "
                         "from config.yaml and do not establish efficacy or safety."),
        )
        kept = {d.drug_name for d in drugs}
        self._tr("build_brief", candidates=len(drugs),
                 dropped=[r["drug_name"] for r in top_candidates if r["drug_name"] not in kept])

    # ----- validate guardrails + persist outputs/trace -----
    def _validate_and_save(self):
        """Parts 6.2 & 6.3 — enforce the citation guardrail, then persist the artifacts.

        Guardrail (anti-hallucination, per the spec's "no fabricated citations"): reject
        the brief if any citation PMID isn't in `self.allowed_pmids`. Make the check
        observable — record its outcome (e.g. a trace/log entry with how many citations
        were verified and how many rejected) so the guardrail leaves evidence even on a
        clean run (the rubric asks for this shown at least once).

        Then write the three deliverables (create `outputs/` and `runs/` as needed; use a
        filesystem-safe filename — no spaces or "/"):
          * outputs/brief_<Disease>.json  — the machine-readable brief (Pydantic → JSON)
          * outputs/brief_<Disease>.md    — the readable brief (via reporting.brief_to_markdown)
          * runs/trace_<timestamp>.jsonl  — one JSON record per trace step
        """
        verified = rejected = 0
        bad = []
        for c in self.brief.candidates:
            for e in c.citations:
                if e.pmid in self.allowed_pmids:
                    verified += 1
                else:
                    rejected += 1
                    bad.append(e.pmid)
        self._tr("citation_guardrail", verified=verified, rejected=rejected, rejected_pmids=bad)
        if rejected:
            raise ValueError(f"Brief rejected: {rejected} citation(s) not in retrieval cache: {bad}")

        safe = re.sub(r"[^A-Za-z0-9]+", "_", self.disease).strip("_") or "disease"
        out_dir, runs_dir = Path("outputs"), Path("runs")
        out_dir.mkdir(exist_ok=True)
        runs_dir.mkdir(exist_ok=True)

        jpath, mpath = out_dir / f"brief_{safe}.json", out_dir / f"brief_{safe}.md"
        jpath.write_text(self.brief.model_dump_json(indent=2), encoding="utf-8")
        mpath.write_text(brief_to_markdown(self.brief), encoding="utf-8")
        self._tr("save", json=str(jpath), markdown=str(mpath))

        tpath = runs_dir / f"trace_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"
        with open(tpath, "w", encoding="utf-8") as f:
            for rec in self.trace:
                f.write(json.dumps(rec, default=str) + "\n")