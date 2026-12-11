# Defines all Pydantic data models for structuring inputs and outputs across the application.
from pydantic import BaseModel, Field, HttpUrl
from typing import List, Optional, Literal

class EvidenceItem(BaseModel):
    pmid: str
    title: str
    year: int
    snippet: str
    url: Optional[HttpUrl] = None

class CandidateDrug(BaseModel):
    drug_name: str
    mechanism_hypothesis: str
    rationale: str
    evidence_level: Literal["preclinical","phase-1","phase-2","phase-3"]
    score: float = Field(ge=0)
    citations: List[EvidenceItem]

class RepurposingBrief(BaseModel):
    disease: str
    date_run: str
    method_summary: str
    candidates: List[CandidateDrug]
    limitations: str

class EvidenceContext(BaseModel):
    pmid: str
    model: Literal["human","animal","in_vitro"]
    outcome: Literal["benefit","no_effect","harm","mixed"]

class CandidateEvidence(BaseModel):
    drug_name: str
    normalized_name: str
    pmids: List[str]
    contexts: List[EvidenceContext]
    mechanism_terms: List[str]
    evidence_tier: Literal["preclinical","phase-1","phase-2","phase-3"]
    entity_type: Literal[
        "single_agent",           # e.g., Metformin
        "fixed_dose_combo",       # e.g., Lopinavir/Ritonavir
        "drug_class",             # e.g., Hypoglycemic Agents
        "delivery_system",        # e.g., Nanocarriers, Liposomes
        "device_or_procedure",
        "nutraceutical_or_supplement",
        "other"
    ] = "other"
    confidence: float = Field(ge=0, le=1)

class RerankResponse(BaseModel):
    ordered_ids: List[str] = Field(
        default_factory=list, description="Document IDs ranked most→least relevant"
    )

class Narrative(BaseModel):
    mechanism_hypothesis: str = Field(..., description="≤2 lines: pathway/target linking drug to disease")
    rationale: str = Field(..., description="≤2 lines: signal type, model/population, direction of effect")
