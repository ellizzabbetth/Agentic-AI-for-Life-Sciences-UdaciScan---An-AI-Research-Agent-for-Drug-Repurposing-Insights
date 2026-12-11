"""
CLI entry point for UdaciScan.

Examples:
    # Run the Part 7 demo diseases (Parkinson's, NASH/MASLD, Glioblastoma):
    python run_udaciscan.py

    # Run one or more specific diseases:
    python run_udaciscan.py "Parkinson's disease" "Glioblastoma"

    # Override the confidence threshold for this run (Part 2):
    python run_udaciscan.py "Parkinson's disease" --tau 0.6

Each run writes:
    outputs/brief_<Disease>.json   (machine-readable, valid RepurposingBrief)
    outputs/brief_<Disease>.md     (human-readable, cited)
    runs/trace_<timestamp>.jsonl   (audit trail of the agent's trajectory)
"""
import json
import argparse

import agent  # module import so a --tau override can reach the confidence gate
from agent import UdaciScanAgent

# Part 7 — at least three diseases; fallback is expected to trigger for at least one.
# (Avoid "/" in a disease name — it becomes part of the output filename.)
DEFAULT_DISEASES = ["Parkinson's disease", "NASH", "Glioblastoma"]


def run_one(disease: str) -> None:
    print(f"\n{'=' * 70}\nRunning UdaciScan for: {disease}\n{'=' * 70}")
    result = UdaciScanAgent(disease=disease).run()

    print("\n--- Structured JSON Brief (Pydantic) ---")
    print(result["brief"].model_dump_json(indent=2))

    print("\n--- Execution Trace ---")
    for step in result["trace"]:
        print(json.dumps(step))

    print(f"\nDone. Outputs saved for '{disease}'.")


def main() -> None:
    parser = argparse.ArgumentParser(description="UdaciScan drug-repurposing research agent")
    parser.add_argument("diseases", nargs="*", default=DEFAULT_DISEASES,
                        help="One or more disease names (defaults to the Part 7 demo set).")
    parser.add_argument("--tau", type=float, default=None,
                        help="Override the confidence threshold for this run.")
    args = parser.parse_args()

    if args.tau is not None:
        agent.settings.tau = args.tau
        print(f"[config] tau overridden for this run: {args.tau}")

    for disease in args.diseases:
        run_one(disease)


if __name__ == "__main__":
    main()
