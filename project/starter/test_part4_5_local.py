import extractor
from schema import CandidateEvidence, EvidenceContext
from scoring import score_from_features

# ---- Part 4: stub the LLM ----
fake = {"candidates": [
    {"drug_name": "Metformin", "normalized_name": "Metformin", "entity_type": "single_agent",
     "pmids": ["111", "999"], "evidence_tier": "Phase II",
     "contexts": [{"pmid": "111", "model": "human", "outcome": "benefit"},
                  {"pmid": "999", "model": "human", "outcome": "benefit"}],
     "mechanism_terms": ["AMPK", "ampk"], "confidence": 0.8},
    {"drug_name": "SGLT2 inhibitors", "normalized_name": "SGLT2 inhibitors",
     "entity_type": "single_agent", "pmids": ["111"], "evidence_tier": "phase-2",
     "contexts": [], "mechanism_terms": [], "confidence": 0.9},
    {"drug_name": "Nanoparticles", "normalized_name": "Nanoparticles",
     "entity_type": "delivery_system", "pmids": ["111"], "evidence_tier": "phase-1",
     "contexts": [], "mechanism_terms": [], "confidence": 0.9},
    {"drug_name": "Ghostdrug", "normalized_name": "Ghostdrug", "entity_type": "single_agent",
     "pmids": ["999"], "evidence_tier": "phase-3",
     "contexts": [], "mechanism_terms": [], "confidence": 0.9},
]}
extractor.chat_json = lambda *a, **k: fake
docs = [{"id": "PMID:111", "metadata": {"pmid": "111", "year": 2020}, "text": "metformin trial"}]
out = extractor.llm_extract_candidates("Alzheimer", docs, {"111"})

assert [c.normalized_name for c in out] == ["Metformin"], [c.normalized_name for c in out]
m = out[0]
assert m.pmids == ["111"]                       # 999 dropped
assert m.evidence_tier == "phase-2"             # "Phase II" coerced
assert len(m.contexts) == 1                     # out-of-cache context dropped
assert m.mechanism_terms == ["AMPK"]            # deduped

# ---- Part 5 ----
def mk(tier, model, outcome, pmids, conf, mech):
    return CandidateEvidence(
        drug_name="x", normalized_name="x", pmids=pmids,
        contexts=[EvidenceContext(pmid=pmids[0], model=model, outcome=outcome)],
        mechanism_terms=mech, evidence_tier=tier,
        entity_type="single_agent", confidence=conf)

strong = mk("phase-3", "human", "benefit", ["1", "2", "3"], 0.9, ["a", "b", "c"])
weak = mk("preclinical", "in_vitro", "benefit", ["4"], 0.5, ["a"])
s1, s2 = score_from_features("d", strong), score_from_features("d", weak)
assert s1 > s2 and 0 <= s2 <= s1 <= 1
assert score_from_features("d", strong) == s1   # deterministic
print("parts 4 & 5 ok:", round(s1, 3), round(s2, 3))