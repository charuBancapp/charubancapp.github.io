"""Check retrieval and citation validation, then write the public example results."""
from io import BytesIO
import json
from pathlib import Path
from unittest.mock import patch

from runbook_rag import answer

CASES = (
    ("What should I do about a missing settlement file?", "RB-01"),
    ("How should I handle a duplicate batch?", "RB-02"),
    ("Bank funding ties but ledger posting is missing. What should I check?", "RB-04"),
    ("How do I reset my password?", None),
)


def evaluate():
    cases = []
    for question, expected in CASES:
        result = answer(question)
        actual = result["evidence"][0]["id"] if result["evidence"] else None
        if actual != expected:
            raise RuntimeError(f"Unexpected retrieval result: {question}: {actual}")
        cases.append({"question": question, **result})
    question = CASES[0][0]
    for reference, mode in (("RB-01:1", "verified_extraction"), ("RB-99:1", "abstain")):
        response = json.dumps({"response": json.dumps({"claim_ids": [reference]})}).encode()
        with patch("runbook_rag.urlopen", return_value=BytesIO(response)):
            actual = answer(question, model="test-model")["mode"]
        if actual != mode:
            raise RuntimeError(f"Unexpected citation validation result for {reference}: {actual}")
    return {"cases": cases, "mocked_model_checks": 2}


if __name__ == "__main__":
    result = json.dumps(evaluate(), indent=2, ensure_ascii=False)
    Path(__file__).with_name("rag-results.json").write_text(result + "\n", encoding="utf-8")
    print(result)
