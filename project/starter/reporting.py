"""
Part 6.2 — Human-readable Markdown rendering.
"""
from schema import RepurposingBrief


def brief_to_markdown(brief: RepurposingBrief) -> str:
    """Part 6.2 — Render a `RepurposingBrief` to a Markdown string (highest score first)."""
    out = [
        f"# Drug Repurposing Brief: {brief.disease}",
        "",
        f"*Run date: {brief.date_run}*",
        "",
        "## Method",
        brief.method_summary,
        "",
        "## Ranked candidates",
        "",
    ]
    ranked = sorted(brief.candidates, key=lambda c: (-c.score, c.drug_name.lower()))
    if not ranked:
        out += ["_No candidates passed validation._", ""]
    for i, c in enumerate(ranked, 1):
        out += [
            f"### {i}. {c.drug_name}",
            f"- **Score:** {c.score:.3f}",
            f"- **Evidence level:** {c.evidence_level}",
            f"- **Mechanism hypothesis:** {c.mechanism_hypothesis}",
            f"- **Rationale:** {c.rationale}",
            "- **Citations:**",
        ]
        for e in c.citations:
            link = f"[PMID:{e.pmid}]({e.url})" if e.url else f"PMID:{e.pmid}"
            out.append(f"  - {link} ({e.year}) {e.title}")
        out.append("")
    out += ["## Limitations", brief.limitations, ""]
    return "\n".join(out)