# """
# Part 5 — Deterministic scoring & ranking.

# You implement `score_from_features`. It must be PURE and deterministic (no LLM calls,
# no randomness) so runs are reproducible. All tunable numbers live in `config.yaml` —
# read them from the dicts loaded below rather than hard-coding values.

# The score blends the signals the project spec lists (evidence tier, model × outcome,
# mechanism coverage, evidence volume, extractor confidence) with an optional bonus for
# human-benefit evidence at phase-2 or higher. How you turn each signal into a number
# and combine them is your design decision — the weights in `W` (and the bonus) are the
# knobs; the shape of the blend is up to you.
# """
# from typing import List
# from schema import CandidateEvidence
# from config import load_settings

# # GIVEN: the tunable weights from config.yaml (scoring section). Use these.
# _S = load_settings().scoring
# EVIDENCE_WEIGHTS = _S["evidence_weights"]   # evidence_tier  -> strength
# MODEL_WEIGHTS    = _S["model_weights"]      # human/animal/in_vitro -> preference
# OUTCOME_WEIGHTS  = _S["outcome_weights"]    # benefit/mixed/no_effect/harm -> utility
# W                = _S["weights"]            # blend coefficients: tier/quality/mechanism/volume/confidence
# BONUS            = _S["bonus"].get("human_benefit_phase2plus", 0.2)


# def score_from_features(disease: str, c: CandidateEvidence) -> float:
#     """Part 5.1 — Return a deterministic score for candidate `c`.

#     Available on `c` (see schema.CandidateEvidence): `evidence_tier`, `contexts`
#     (each with `.model` and `.outcome`), `mechanism_terms`, `pmids`, `confidence`.
#     Available weights: EVIDENCE_WEIGHTS, MODEL_WEIGHTS, OUTCOME_WEIGHTS, W, BONUS.

#     Requirements:
#       * Combine the five signals using the config weights `W`.
#       * Apply the phase-2+ human-benefit BONUS when it applies.
#       * Keep the result in a sensible bounded range and round it so equal scores are
#         stable (the agent ranks descending and needs deterministic ordering).

#     The exact per-signal math (how counts become a magnitude, how model and outcome
#     combine, etc.) is yours to decide and justify.
#     """
#     # TODO(Part 5.1): compute and return the deterministic, weighted, bounded score.
#     raise NotImplementedError("Implement score_from_features (Part 5.1)")


import math
from typing import List
from schema import CandidateEvidence
from config import load_settings

_S = load_settings().scoring
EVIDENCE_WEIGHTS = _S["evidence_weights"]
MODEL_WEIGHTS    = _S["model_weights"]
OUTCOME_WEIGHTS  = _S["outcome_weights"]
W                = _S["weights"]
BONUS            = _S["bonus"].get("human_benefit_phase2plus", 0.2)

VOLUME_SATURATION = 10     # PMIDs at which the volume signal reaches 1.0
MECHANISM_SATURATION = 5   # distinct mechanism terms at which coverage reaches 1.0
_PHASE2PLUS = {"phase-2", "phase-3", "phase2", "phase3", "phase_2", "phase_3"}


def _get(obj, name, default=None):
    """Works for dataclass/pydantic objects and plain dicts."""
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def _norm(value: float, table: dict) -> float:
    """Min-max normalize against the config table so the result is in [0, 1]
    whatever range the config uses (e.g. harm = -1 or 0)."""
    lo, hi = min(table.values()), max(table.values())
    return 0.0 if hi == lo else (value - lo) / (hi - lo)


def _tier_signal(c) -> float:
    tier = str(_get(c, "evidence_tier", "") or "")
    return _norm(EVIDENCE_WEIGHTS.get(tier, min(EVIDENCE_WEIGHTS.values())), EVIDENCE_WEIGHTS)


def _quality_signal(c) -> float:
    """Mean over contexts of model_preference x outcome_utility (both normalized).
    A human benefit scores 1.0; an in-vitro benefit is discounted by its model
    weight; harm and no-effect contribute about 0. No contexts -> 0."""
    vals = []
    for x in _get(c, "contexts", []) or []:
        m, o = _get(x, "model"), _get(x, "outcome")
        if m in MODEL_WEIGHTS and o in OUTCOME_WEIGHTS:
            vals.append(_norm(MODEL_WEIGHTS[m], MODEL_WEIGHTS) * _norm(OUTCOME_WEIGHTS[o], OUTCOME_WEIGHTS))
    return sum(vals) / len(vals) if vals else 0.0


def _mechanism_signal(c) -> float:
    n = len({str(t).strip().lower() for t in (_get(c, "mechanism_terms", []) or []) if str(t).strip()})
    return min(n / MECHANISM_SATURATION, 1.0)


def _volume_signal(c) -> float:
    n = len(set(_get(c, "pmids", []) or []))
    return min(1.0, math.log1p(n) / math.log1p(VOLUME_SATURATION))


def _confidence_signal(c) -> float:
    try:
        return max(0.0, min(1.0, float(_get(c, "confidence", 0.0) or 0.0)))
    except (TypeError, ValueError):
        return 0.0


def _bonus_applies(c) -> bool:
    tier = str(_get(c, "evidence_tier", "") or "").strip().lower()
    if tier not in _PHASE2PLUS:
        return False
    return any(_get(x, "model") == "human" and _get(x, "outcome") == "benefit"
               for x in _get(c, "contexts", []) or [])


def score_from_features(disease: str, c: CandidateEvidence) -> float:
    signals = {
        "tier": _tier_signal(c),
        "quality": _quality_signal(c),
        "mechanism": _mechanism_signal(c),
        "volume": _volume_signal(c),
        "confidence": _confidence_signal(c),
    }
    total_w = sum(W.get(k, 0.0) for k in signals) or 1.0
    base = sum(W.get(k, 0.0) * v for k, v in signals.items()) / total_w   # in [0, 1]
    score = base + (BONUS if _bonus_applies(c) else 0.0)
    return round(max(0.0, min(1.0, score)), 6)