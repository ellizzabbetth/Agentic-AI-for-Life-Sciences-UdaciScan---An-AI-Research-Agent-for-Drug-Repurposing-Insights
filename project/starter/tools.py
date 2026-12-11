"""
Thin tool wrappers that the agent calls.

    Part 1.1  ->  tool_retrieve_internal
    Part 1.2  ->  tool_evaluate_retrieval
    Part 1.3  ->  llm_rerank_docs
    Part 3.1  ->  tool_fetch_live

A "doc" is the dict shape produced by retrieve_internal():
    {"id": "PMID:123", "distance": 0.31, "metadata": {"pmid": "123", "year": 2023, ...}, "text": "..."}
"""
from __future__ import annotations
import json
import re
from typing import List, Dict, Any

# GIVEN infrastructure — wrapped, not reimplemented.
from retrieval_tools import retrieve_internal, evaluate_retrieval
from vectorstore import get_vs
from config import load_settings
from llm_utils import embed, chat_json
from ls_action_space.action_space import query_pubmed

try:  # optional, best-effort
    from ls_action_space.action_space import extract_pdf_content
except ImportError:
    extract_pdf_content = None

settings = load_settings()


# ---------------------------------------------------------------------------
# Part 1 — Internal retrieval + confidence
# ---------------------------------------------------------------------------

def tool_retrieve_internal(query: str, k: int | None = None) -> List[Dict[str, Any]]:
    """Part 1.1 — Retrieve the top-k documents for `query` from the internal store."""
    k = k if k is not None else settings.k
    return retrieve_internal(query, k)


def tool_evaluate_retrieval(query: str, docs: List[Dict[str, Any]]) -> float:
    """Part 1.2 — Confidence in [0, 1] for `docs` given `query`."""
    score = float(evaluate_retrieval(query, docs))
    return max(0.0, min(1.0, score))


def _heuristic_rerank(docs: List[Dict[str, Any]], top_k: int) -> List[Dict[str, Any]]:
    """Fallback: sort by vector distance (lower = closer), break ties by recency."""
    def key(d: Dict[str, Any]):
        dist = d.get("distance")
        dist = float(dist) if dist is not None else float("inf")
        year = (d.get("metadata") or {}).get("year") or 0
        try:
            year = int(year)
        except (TypeError, ValueError):
            year = 0
        return (dist, -year)
    return sorted(docs, key=key)[:top_k]


def llm_rerank_docs(query: str, docs: List[Dict[str, Any]], top_k: int) -> List[Dict[str, Any]]:
    """Part 1.3 — Reorder docs by relevance; output is always a subset of the input."""
    if not docs or top_k <= 0:
        return []
    if len(docs) == 1:
        return docs[:1]

    candidates = [
        {"idx": i,
         "title": (d.get("metadata") or {}).get("title", ""),
         "snippet": (d.get("text") or "")[:500]}
        for i, d in enumerate(docs)
    ]
    system = ("You are a biomedical literature relevance ranker. Given a query and "
              "candidate documents, rank them from most to least relevant to the query.")
    user = (f"Query: {query}\n\nCandidates (JSON):\n{json.dumps(candidates)}\n\n"
            f'Return JSON only: {{"ranking": [<idx>, ...]}} listing the best '
            f"{min(top_k, len(docs))} candidate idx values, most relevant first. "
            "Use only idx values from the candidates.")
    try:
        resp = chat_json(system, user)
        ranking = resp.get("ranking", []) if isinstance(resp, dict) else []
        seen, ordered = set(), []
        for idx in ranking:
            if isinstance(idx, int) and 0 <= idx < len(docs) and idx not in seen:
                seen.add(idx)
                ordered.append(docs[idx])
        if not ordered:
            return _heuristic_rerank(docs, top_k)
        if len(ordered) < top_k:
            chosen = {id(d) for d in ordered}
            ordered.extend(d for d in _heuristic_rerank(docs, len(docs)) if id(d) not in chosen)
        return ordered[:top_k]
    except Exception as e:
        print(f"rerank fallback: {e}")
        return _heuristic_rerank(docs, top_k)


# ---------------------------------------------------------------------------
# Part 3 — Live fetch + upsert (fallback path)
# ---------------------------------------------------------------------------

def _record_to_text(rec: Dict[str, Any], full_text: bool) -> str:
    """Title + abstract (+ best-effort PDF text)."""
    title = (rec.get("title") or "").strip()
    abstract = (rec.get("abstract") or "").strip()
    text = f"{title}\n\n{abstract}".strip()

    if full_text and extract_pdf_content:
        pdf_src = rec.get("pdf_url") or rec.get("pdf_path") or rec.get("pdf")
        if pdf_src:
            try:
                pdf_text = extract_pdf_content(pdf_src)
                if isinstance(pdf_text, str) and pdf_text.strip():
                    text = f"{text}\n\n{pdf_text.strip()[:8000]}"
            except Exception:
                pass
    return text


def _record_to_metadata(rec: Dict[str, Any], pmid: str) -> Dict[str, Any]:
    """Chroma metadata must be scalars: no lists, no None."""
    mesh = rec.get("mesh_terms") or []
    if isinstance(mesh, (list, tuple)):
        mesh = "; ".join(str(m) for m in mesh)
    try:
        year = int(rec.get("year") or 0)
    except (TypeError, ValueError):
        year = 0
    return {
        "pmid": pmid,
        "title": str(rec.get("title") or ""),
        "year": year,
        "doi": str(rec.get("doi") or ""),
        "mesh_terms": str(mesh),
        "source": "pubmed_live",
    }


def tool_fetch_live(query: str, n: int | None = None, full_text: bool = False) -> int:
    """Part 3.1 — Fetch live PubMed records, embed, upsert; return number newly added."""
    n = n if n is not None else settings.live_fetch_n

    try:
        records = query_pubmed(query, max_results=n) or []
    except Exception as e:
        print(f"live fetch failed: {e}")
        return 0

    ids, texts, metas, seen = [], [], [], set()
    for rec in records:
        pmid = str(rec.get("pmid") or "").strip()
        if not pmid or pmid in seen:
            continue
        text = _record_to_text(rec, full_text)
        if not text:
            continue
        seen.add(pmid)
        ids.append(f"PMID:{pmid}")
        texts.append(text)
        metas.append(_record_to_metadata(rec, pmid))

    if not ids:
        return 0

    vs = get_vs(settings.chroma_path, settings.collection)
    try:
        existing = set(vs.get(ids=ids).get("ids", []))
    except Exception:
        existing = set()

    embeddings = embed(texts)
    vs.upsert(ids=ids, embeddings=embeddings, documents=texts, metadatas=metas)
    return len([i for i in ids if i not in existing])


def requery_after_fetch(query: str, k: int | None = None):
    """Part 3.2 helper — re-retrieve after the upsert and recompute confidence."""
    docs = tool_retrieve_internal(query, k)
    conf = tool_evaluate_retrieval(query, docs)
    return docs, conf
