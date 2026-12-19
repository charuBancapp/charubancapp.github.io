"""Synthetic bank narration linkage; all scores are review suggestions.
Install Splink 4 and pandas, then run this file with Python.
"""
import re
import math
from collections import defaultdict
import pandas as pd
from splink import DuckDBAPI, Linker, SettingsCreator, block_on
from splink.comparison_library import CustomComparison
from splink.comparison_level_library import ExactMatchLevel, ElseLevel, NullLevel

ALIASES = {"rfd": "refund", "refund": "refund", "instlmt": "instalment",
           "emi": "instalment", "installment": "instalment", "instalment": "instalment"}

def semantic_intent(text):
    tags = {ALIASES[x] for x in re.findall(r"[a-z]+", text.lower()) if x in ALIASES}
    return next(iter(tags)) if len(tags) == 1 else None

def row(uid, narration, day="2026-12-15", currency="INR"):
    return {"unique_id": uid, "narration": narration, "intent": semantic_intent(narration),
            "business_date": day, "currency": currency, "amount_minor": 125000}

bank = pd.DataFrame([row("B-01", "RFD SHOP 0012"), row("B-02", "EMI LN 0074")])
ledger = pd.DataFrame([row("G-01", "MERCHANT REFUND 0012"), row("G-02", "LOAN INSTLMT 0074"),
                       row("G-03", "MERCHANT REFUND 0012", "2026-12-16"),
                       row("G-04", "MERCHANT REFUND 0012", currency="USD"),
                       row("G-05", "MERCHANT REFUND 0099")])
intent_evidence = CustomComparison(output_column_name="intent", comparison_levels=[
    NullLevel("intent"),
    ExactMatchLevel("intent").configure(m_probability=.90, u_probability=.20),
    ElseLevel().configure(m_probability=.10, u_probability=.80),
])
PAIR_PRIOR = .05
ANY_COUNTERPART = .65
settings = SettingsCreator(
    link_type="link_only",
    probability_two_random_records_match=PAIR_PRIOR,
    comparisons=[intent_evidence],
    blocking_rules_to_generate_predictions=[block_on("currency", "amount_minor", "business_date")],
    additional_columns_to_retain=["narration"],
    retain_matching_columns=True,
)
linker = Linker([bank, ledger], settings, DuckDBAPI(), input_table_aliases=["bank", "ledger"],
                set_up_basic_logging=False)
def posterior(group, evidence):
    """Compare one eligible candidate or none. No score authorizes closure."""
    pair_prior_log2 = math.log2(PAIR_PRIOR / (1 - PAIR_PRIOR))
    candidate_prior = ANY_COUNTERPART / len(group) if group else 0.0
    weights = []
    for row in group:
        state = evidence.get((row.unique_id_l, row.unique_id_r), "missing")
        narration_lr = 2 ** (row.match_weight - pair_prior_log2)
        reference_lr = {"missing": 1.0, "confirmed": .80 / .05, "conflict": 0.0}[state]
        weights.append((row.unique_id_r, candidate_prior * narration_lr * reference_lr, state))
    none_weight = 1 - ANY_COUNTERPART
    total = none_weight + sum(weight for _, weight, _ in weights)
    ranked = sorted(((rid, weight / total, state) for rid, weight, state in weights),
                    key=lambda x: (-x[1], x[0]))
    return ranked, none_weight / total

def review(ranked, none):
    if not ranked:
        return "Keep open: no candidate inside this block"
    if any(state == "conflict" for _, _, state in ranked):
        return "Quarantine the conflict; keep the case open"
    first = ranked[0][1]
    second = max(ranked[1][1] if len(ranked) > 1 else 0, none)
    if first >= .90 and first - second >= .15:
        return "Prioritize for independent review; no closure"
    return "Abstain: keep open and request corroboration"

result = linker.inference.predict(threshold_match_weight=-100).as_pandas_dataframe()
by_row = defaultdict(list)
for candidate in result.itertuples(index=False):
    by_row[candidate.unique_id_l].append(candidate)
assert len(result) == 6, "Block on date, currency and exact minor units"
assert {x.unique_id_r for x in by_row["B-01"]} == {"G-01", "G-02", "G-05"}
tie, none = posterior(by_row["B-01"], {})
assert math.isclose(tie[0][1], tie[1][1]) and review(tie, none).startswith("Abstain")
assert math.isclose(sum(p for _,p,_ in tie) + none, 1)
positive = {("B-01","G-01"): "confirmed"}
rank, p0 = posterior(by_row["B-01"], positive)
assert rank[0][0] == "G-01" and review(rank, p0).startswith("Prioritize")
conflict = {("B-01","G-01"): "conflict"}
rank, p0 = posterior(by_row["B-01"], conflict)
assert next(p for rid,p,_ in rank if rid == "G-01") == 0 and review(rank, p0).startswith("Quarantine")
assert posterior([], {}) == ([], 1.0)
for scenario, evidence in [("Uncorroborated", {}), ("Confirmed", positive), ("Conflict", conflict)]:
    for bank_id in bank["unique_id"]:
        ranked, none = posterior(by_row[bank_id], evidence)
        print(scenario, bank_id, review(ranked, none), f"| none within block: {none:.1%}")
        for candidate, p, state in ranked:
            print(f"  {candidate}: {p:.1%} | reference evidence: {state}")
print("Synthetic fixed weights, not calibrated. Read-only; no closure, posting or bank connection.")
