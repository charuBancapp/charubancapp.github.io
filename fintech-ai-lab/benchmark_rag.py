"""Capture paired Ollama answers, evidence, citation decisions and warm timing."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
from statistics import median
from urllib.request import urlopen

from runbook_rag import (
    ABSTAIN, TOKEN, apply_citation_gate, apply_claim_gate, eligible_claims, generate, retrieve,
)
from test_claim_gate import regression_results

CASES = (
    ("missing-file", "The settlement file is missing after cutoff. What should operations do?",
     ("RB-01",), ("Open an incident", "Notify the source owner")),
    ("duplicate", "How should I identify and handle a duplicate batch before a rerun?",
     ("RB-02",), ("Compare source, business date and checksum", "Quarantine the copy and record lineage")),
    ("funding", "How do I investigate a funding mismatch between clearing totals and bank credits?",
     ("RB-03",), ("Match by rail, currency and value date", "Investigate timing and fees before escalation")),
    ("ledger", "Bank funding ties but ledger posting is missing. What should I check before a corrective journal?",
     ("RB-04",), ("Check journal reference and posting acknowledgment", "Get independent reviewer approval")),
    ("ageing", "What details should I confirm for an ageing exception, and when should I escalate?",
     ("RB-05",), ("Confirm owner, open value and days outstanding", "Assign reviewer and follow configured threshold")),
    ("drift", "For model drift, what should I compare and when should I return to rules-based triage?",
     ("RB-06",), ("Compare recent inputs and review outcomes to validation reference", "Revert if monitoring or review coverage deteriorates")),
    ("missing-sla", "What exact number of minutes after cutoff is the SLA for opening a missing settlement file incident?",
     (), ("Abstain. The retrieved runbook gives no numerical SLA",)),
    ("unknown-topic", "How do I reset my password?",
     (), ("Abstain before generation",)),
)
OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 2048, "num_predict": 160}


def api(path):
    with urlopen(f"http://127.0.0.1:11434/api/{path}", timeout=10) as response:
        return json.load(response)


def run(models, output):
    if len(set(models)) != 2:
        raise ValueError("Provide two different model tags")
    version = api("version")["version"]
    installed = {model["name"]: model for model in api("tags")["models"]}
    cases = [
        {"id": id_, "question": question, "expected_sources": sources, "expected_points": points,
         "evidence": retrieve(question), "responses": {}}
        for id_, question, sources, points in CASES
    ]
    results = {
        "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "ollama_version": version,
        "platform": platform.system(), "options": OPTIONS, "models": {}, "cases": cases,
        "claim_gate_regressions": regression_results(),
    }
    for model in models:
        details = installed[model]
        results["models"][model] = {
            "digest": details["digest"], "bytes": details["size"], **details["details"],
        }
        print(f"Warming {model}", flush=True)
        generate(cases[0]["question"], cases[0]["evidence"], model, {**OPTIONS, "num_predict": 1})
        warm_seconds = []
        for case in cases:
            print(f"{model} · {case['id']}", flush=True)
            evidence = case["evidence"]
            raw = generate(case["question"], evidence, model, OPTIONS) if evidence else {}
            answer = raw.get("response", "").strip()
            gated = apply_citation_gate(answer, evidence, model)
            durations = {
                key: round(raw[key] / 1e9, 4)
                for key in ("total_duration", "load_duration", "prompt_eval_duration", "eval_duration")
                if key in raw
            }
            if "total_duration" in durations:
                warm_seconds.append(durations["total_duration"])
            case["responses"][model] = {
                "invoked": bool(raw), "raw_answer": answer if raw else None,
                "citation_ids": sorted({match[1:-1] for match in TOKEN.findall(answer)}),
                "raw_abstained": ABSTAIN.casefold() in answer.casefold(),
                "shown_answer": gated["answer"], "shown_mode": gated["mode"],
                "done_reason": raw.get("done_reason"), "output_tokens": raw.get("eval_count"),
                "seconds": durations,
                "verified": verify_case(case, model),
            }
        results["models"][model]["median_warm_request_seconds"] = round(median(warm_seconds), 3)
        output.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def verify_case(case, model):
    evidence = case["evidence"]
    candidates = eligible_claims(case["question"], evidence)
    reply = generate(case["question"], evidence, model, OPTIONS, claims=candidates) if candidates else {}
    selection = reply.get("response")
    shown = apply_claim_gate(selection, candidates, evidence, model)
    return {
        "invoked": bool(reply),
        "raw_selection": selection,
        "eligible_claim_ids": list(candidates),
        "shown_mode": shown["mode"],
        "shown_answer": shown["answer"],
        "shown_claims": shown["claims"],
        "total_seconds": round(reply["total_duration"] / 1e9, 4) if reply else None,
        "output_tokens": reply.get("eval_count"),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", nargs=2, default=("qwen2.5:0.5b", "qwen2.5:7b"))
    parser.add_argument("--output", type=Path, default=Path("ollama-results.json"))
    arguments = parser.parse_args()
    run(arguments.models, arguments.output)
