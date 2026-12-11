"""
Part 4 — Candidate extraction (LLM information extraction).

Asks an LLM to read the reranked docs and return structured drug candidates,
then VALIDATES and FILTERS the result:
  * keep only single substances / fixed-dose combos
  * every PMID must be in `allowed_pmids` (the retrieved cache)
  * each survivor must validate against CandidateEvidence / EvidenceContext
"""
import re
import logging
from typing import List, Dict, Any
from llm_utils import chat_json
from schema import CandidateEvidence, EvidenceContext

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# GIVEN helpers (unchanged from the starter)
# ---------------------------------------------------------------------------
_BAD_TOKEN_RE = re.compile(
    r"\b("
    r"agents?|class|classes|therapy|therapies|treatment|treatments|regimen|strategy|strategies|approach|approaches|"
    r"nanocarrier|nanocarriers|nanoparticle|nanoparticles|liposome|liposomes|micelle|micelles|hydrogel|hydrogels|"
    r"scaffold|scaffolds|vector|vectors|delivery|platform|formulation|formulations|device|devices"
    r")\b",
    re.I,
)


def _looks_like_single_substance(name: str) -> bool:
    """GIVEN: True if `name` looks like a single active substance or fixed-dose combo."""
    n = name.strip()
    if not n or len(n) < 3:
        return False
    if _BAD_TOKEN_RE.search(n):
        return False
    if "/" in n and len(n.split("/")) <= 3:
        return True
    if n.lower().endswith(" agents"):
        return False
    return True


def _payload(disease: str, docs: List[Dict[str, Any]], limit_docs: int = 12) -> str:
    """GIVEN: build the compact content payload (with a schema example) for the LLM."""
    items = []
    for d in docs[: min(limit_docs, len(docs))]:
        items.append({
            "id": d.get("id"),
            "pmid": (d.get("metadata") or {}).get("pmid"),
            "year": int((d.get("metadata") or {}).get("year") or 0),
            "mesh": (d.get("metadata") or {}).get("mesh") or [],
            "snippet": (d.get("text") or "").replace("\n", " ")[:800],
        })
    return str({
        "task": "Extract drug candidates and evidence features for repurposing.",
        "disease": disease,
        "docs": items,
        "response_schema": [{
            "drug_name": "Metformin",
            "normalized_name": "Metformin",   # INN/USAN if possible
            "pmids": ["12345678", "34567890"],
            "contexts": [{"pmid": "12345678", "model": "human", "outcome": "benefit"}],
            "mechanism_terms": ["AMPK", "mitochondria"],
            "evidence_tier": "phase-2",
            "entity_type": "single_agent",
            "confidence": 0.8,
        }],
    })


# ---------------------------------------------------------------------------
# Part 4 implementation
# ---------------------------------------------------------------------------
TIERS = ("preclinical", "phase-1", "phase-2", "phase-3")
MODELS = {"human", "animal", "in_vitro"}
OUTCOMES = {"benefit", "mixed", "no_effect", "harm"}
ALLOWED_ENTITY_TYPES = {"single_agent", "single", "fixed_dose_combo", "combo"}

# Supplements the given blocklist with plural class words it doesn't cover.
_CLASS_PLURAL_RE = re.compile(
    r"\b(inhibitors|agonists|antagonists|blockers|modulators|drugs|medications|"
    r"compounds|derivatives|analogues|analogs)\b|(?:azoles|ides|ines|ins)$", re.I)


def _normalize_tier(raw: Any) -> str | None:
    s = str(raw or "").strip().lower().replace("_", "-").replace(" ", "-")
    if s in TIERS:
        return s
    if "preclin" in s:
        return "preclinical"
    m = re.search(r"(?:phase|ph)-?(1|2|3|i{1,3})\b", s)
    if m:
        return {"1": "phase-1", "i": "phase-1", "2": "phase-2", "ii": "phase-2",
                "3": "phase-3", "iii": "phase-3"}[m.group(1)]
    return None


def _clean_name(name: Any) -> str:
    return re.sub(r"\s+", " ", str(name or "")).strip()


def llm_extract_candidates(
    disease: str,
    docs: List[Dict[str, Any]],
    allowed_pmids: set[str],
) -> List[CandidateEvidence]:
    """Part 4 — Extract candidate drugs, then validate everything the LLM returns."""
    allowed = {str(p).strip() for p in allowed_pmids}
    if not docs or not allowed:
        return []

    system = (
        "You extract drug-repurposing candidates from biomedical literature. Use ONLY the "
        "documents provided. Never invent PMIDs, drugs, or findings. Only list a drug if a "
        "document explicitly studies it for the disease. Each candidate must be one specific "
        "substance or a fixed-dose combination (entity_type 'single_agent' or "
        "'fixed_dose_combo'), never a class, device or platform. evidence_tier is the HIGHEST "
        "stage of evidence in the documents: preclinical, phase-1, phase-2 or phase-3. "
        "Respond with JSON only: {\"candidates\": [ ... ]} following response_schema."
    )
    try:
        resp = chat_json(system, _payload(disease, docs))
    except Exception as e:
        log.warning("LLM extraction failed: %s", e)
        print(f"LLM extraction failed: {e}")
        return []

    if isinstance(resp, dict):
        raw = resp.get("candidates", [])
    elif isinstance(resp, list):
        raw = resp
    else:
        raw = []

    merged: Dict[str, Dict[str, Any]] = {}
    dropped_pmids = 0
    rejected_entities = 0
    rejected_other = 0

    for c in raw:
        if not isinstance(c, dict):
            rejected_other += 1
            continue

        # --- entity check: single substance / fixed-dose combo only ---
        drug = _clean_name(c.get("drug_name"))
        norm = _clean_name(c.get("normalized_name")) or drug
        etype = str(c.get("entity_type", "")).strip().lower()
        if (etype not in ALLOWED_ENTITY_TYPES
                or not _looks_like_single_substance(drug or norm)
                or not _looks_like_single_substance(norm)
                or _CLASS_PLURAL_RE.search(drug)
                or _CLASS_PLURAL_RE.search(norm)):
            rejected_entities += 1
            continue

        # --- PMID whitelist (candidate level) ---
        claimed = [str(p).strip() for p in (c.get("pmids") or c.get("supporting_pmids") or [])]
        pmids = sorted({p for p in claimed if p in allowed})
        dropped_pmids += len([p for p in claimed if p not in allowed])
        if not pmids:
            rejected_other += 1
            continue

        tier = _normalize_tier(c.get("evidence_tier"))
        if tier is None:
            rejected_other += 1
            continue

        # --- contexts: valid enums AND PMID in the cache ---
        ctxs = []
        for x in c.get("contexts") or []:
            if not isinstance(x, dict):
                continue
            model = str(x.get("model", "")).strip().lower().replace("-", "_").replace(" ", "_")
            outcome = str(x.get("outcome", "")).strip().lower().replace("-", "_").replace(" ", "_")
            pmid = str(x.get("pmid", "")).strip()
            if pmid not in allowed:
                dropped_pmids += 1
                continue
            if model in MODELS and outcome in OUTCOMES:
                ctxs.append((pmid, model, outcome))

        mech = []
        seen = set()
        for t in c.get("mechanism_terms") or []:
            t = _clean_name(t)
            if t and t.lower() not in seen:
                seen.add(t.lower())
                mech.append(t)

        try:
            conf = max(0.0, min(1.0, float(c.get("confidence", 0.0))))
        except (TypeError, ValueError):
            conf = 0.0

        # --- merge duplicates by normalized name ---
        key = norm.lower()
        if key not in merged:
            merged[key] = {
                "drug_name": drug or norm,
                "normalized_name": norm,
                "pmids": set(),
                "contexts": set(),
                "mechanism_terms": [],
                "evidence_tier": tier,
                "entity_type": "fixed_dose_combo" if "combo" in etype else "single_agent",
                "confidence": conf,
            }
        m = merged[key]
        m["pmids"] |= set(pmids)
        m["contexts"] |= set(ctxs)
        known = {t.lower() for t in m["mechanism_terms"]}
        m["mechanism_terms"] += [t for t in mech if t.lower() not in known]
        if TIERS.index(tier) > TIERS.index(m["evidence_tier"]):
            m["evidence_tier"] = tier
        m["confidence"] = max(m["confidence"], conf)

    # --- build and validate Pydantic objects ---
    out: List[CandidateEvidence] = []
    for key in sorted(merged):  # deterministic order
        m = merged[key]
        try:
            out.append(CandidateEvidence(
                drug_name=m["drug_name"],
                normalized_name=m["normalized_name"],
                pmids=sorted(m["pmids"]),
                contexts=[EvidenceContext(pmid=p, model=mo, outcome=oc)
                          for p, mo, oc in sorted(m["contexts"])],
                mechanism_terms=m["mechanism_terms"][:10],
                evidence_tier=m["evidence_tier"],
                entity_type=m["entity_type"],
                confidence=m["confidence"],
            ))
        except Exception as e:
            log.warning("Dropping %s: schema validation failed: %s", key, e)

    log.info(
        "extraction: %d kept, %d non-substance rejected, %d other rejected, "
        "%d out-of-cache PMIDs dropped",
        len(out), rejected_entities, rejected_other, dropped_pmids,
    )
    return out