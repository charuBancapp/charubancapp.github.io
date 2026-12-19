"""Synthetic bank narration linkage; all scores are review suggestions.
Install Splink 4 and pandas, then run this file with Python.
"""
import re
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
                       row("G-04", "MERCHANT REFUND 0012", currency="USD")])
intent_evidence = CustomComparison(output_column_name="intent", comparison_levels=[
    NullLevel("intent"),
    ExactMatchLevel("intent").configure(m_probability=.90, u_probability=.20),
    ElseLevel().configure(m_probability=.10, u_probability=.80),
])
settings = SettingsCreator(
    link_type="link_only",
    probability_two_random_records_match=.05,
    comparisons=[intent_evidence],
    blocking_rules_to_generate_predictions=[block_on("currency", "amount_minor", "business_date")],
    additional_columns_to_retain=["narration"],
    retain_matching_columns=True,
)
linker = Linker([bank, ledger], settings, DuckDBAPI(), input_table_aliases=["bank", "ledger"],
                set_up_basic_logging=False)
result = linker.inference.predict(threshold_match_weight=-100).as_pandas_dataframe()
result = result.sort_values(["unique_id_l", "match_weight", "unique_id_r"], ascending=[True, False, True])
assert len(result) == 4, "Only same currency, amount and date pairs should be scored"
assert list(result.groupby("unique_id_l", sort=True).first()["unique_id_r"]) == ["G-01", "G-02"]
result = result[["unique_id_l", "narration_l", "unique_id_r", "narration_r", "match_weight"]]
print(result.to_string(index=False))
print("Review only: fixed demo weights, not trained or calibrated; no automatic matching or posting.")
