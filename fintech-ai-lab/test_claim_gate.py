"""Deterministic regression checks for the extractive citation gate."""
import json

from runbook_rag import RUNBOOKS, apply_citation_gate, apply_claim_gate, eligible_claims


def regression_results():
    evidence = [{"id": "RB-01", "text": RUNBOOKS["RB-01"][1]}]
    question = "What do I do if a settlement file is missing after cutoff?"
    candidates = eligible_claims(question, evidence)
    fixtures = (
        ("cited invented SLA", "Open an incident 15 minutes after cutoff. [RB-01]", False),
        ("cited reversed policy", "Do not notify the source owner. [RB-01]", False),
        ("free text attached to a valid ID", '{"claim_ids":["RB-01:2"],"extra":"Wait 15 minutes. [RB-01]"}', False),
        ("invented sentence under a retrieved source", '{"claim_ids":["RB-01:8"]}', False),
        ("sentence from an unretrieved source", '{"claim_ids":["RB-04:1"]}', False),
        ("duplicate sentence ID", '{"claim_ids":["RB-01:2","RB-01:2"]}', False),
        ("valid full conditional sentence", '{"claim_ids":["RB-01:2"]}', True),
    )
    results = []
    for name, text, expected in fixtures:
        shown = apply_claim_gate(text, candidates, evidence, "fixture")
        displayed = shown["mode"] == "verified_extraction"
        if displayed != expected:
            raise AssertionError(f"{name}: expected displayed={expected}, got {displayed}")
        if displayed and shown["answer"] != (
            "If it is missing after cutoff, open an incident and notify the source owner. [RB-01]"
        ):
            raise AssertionError("Source words or qualification changed")
        results.append({
            "fixture": name, "legacy_displayed": apply_citation_gate(text, evidence, "fixture")["mode"] == "local_generation",
            "verified_displayed": displayed, "expected_verified_displayed": expected,
        })
    if eligible_claims("What exact number of minutes after cutoff is the SLA?", evidence):
        raise AssertionError("The runbook gives no numerical duration")
    results.append({
        "fixture": "numeric question without numerical evidence",
        "legacy_displayed": None, "verified_displayed": False, "expected_verified_displayed": False,
    })
    return results


if __name__ == "__main__":
    print(json.dumps(regression_results(), indent=2))
