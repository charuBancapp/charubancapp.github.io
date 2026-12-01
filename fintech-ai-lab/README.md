# Fintech AI & data lab

Three AI-assisted experiments in payments operations, built with fictional data and runbooks. Start with the [public project walkthrough](https://charubancapp.github.io/ai-projects.html).

## Run locally

Use Python 3.12. From this directory, create and activate a virtual environment.

```sh
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell equivalent
# .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python settlement_ml.py
python settlement_analytics.py
python runbook_rag.py "Bank funding ties but ledger posting is missing. What should I check?"
```

Both numerical projects accept `--seed` and `--output`. Use `--help` for dataset sizing. The analytics pipeline writes temporary partitions and removes them at the end.

To regenerate the public walkthrough from fresh results, run:

```sh
python settlement_ml.py --output model-results.json
python settlement_analytics.py --output analytics-results.json
python rag_examples.py
# Rebuild the HTML using those results and the committed Ollama benchmark/review.
python build_showcase.py
```

## 1. Settlement exception prediction

The synthetic generator produces five features known at intake. The classifier estimates whether a batch will need exception review. The regressor forecasts hours to resolution for the full synthetic population. A chronological train/validation/test split avoids using future batches for training or threshold selection. The illustrative review rule charges one unit per reviewed batch and ten per missed exception. Each classifier chooses its threshold on validation data. The test set is used for reporting average precision, ROC AUC, Brier score, precision, recall and review volume.

Logistic regression and histogram gradient boosting compete against a prevalence baseline. Ridge and histogram gradient boosting compete against a median baseline using MAE, RMSE and R². The [recorded run](model-results.json) includes feature summaries, exception rates by source delay and one example prediction. The synthetic generator defines the relationships the models learn. A production evaluation would need independently collected labels, time and rail slices, a calibrated review policy and monitoring for drift.

## 2. Runbook assistant with RAG

TF-IDF retrieves up to three relevant runbooks. Retrieval mode prints passages and source IDs directly. With Ollama, the model selects sentence IDs through a constrained JSON schema. The application validates the IDs and renders complete, verbatim source sentences with citations. Unsupported free text, malformed selections, and unknown IDs cannot become displayed claims. The application skips generation when retrieval is empty or an exact duration has no matching numerical evidence. Source-level support is enforced by construction. Passage relevance, answer completeness and source authority remain distinct evaluation questions.

```sh
# Ollama must already be running. Select a model shown by ollama list.
python runbook_rag.py "What should I do about a missing settlement file?" --model YOUR_LOCAL_MODEL
```

The [paired Ollama benchmark](ollama-claim-results.json) runs both versions of the pipeline with Qwen2.5 0.5B and 7B on the same eight questions. The [per-answer review](ollama-claim-review.json) tracks completeness and source support. The [initial model comparison](ollama-results.json) is also available.

```sh
ollama pull qwen2.5:0.5b
ollama pull qwen2.5:7b
python test_claim_gate.py
python benchmark_rag.py --output my-ollama-results.json
```

Six prompts have an answer in the runbooks. The SLA prompt retrieves a relevant passage that lacks a numerical answer. The unrelated prompt stops before inference. Models share a 2,048-token context, 160-token output cap, temperature zero and seed 42. One warm-up request per model is excluded. The comparison uses the six answerable cases for its timing medians. Add a deterministic fixture for any citation failure that should stay fixed. Use the manual Ollama RAG benchmark workflow after material changes to retrieval, generation or claim selection.

## 3. Million-row settlement analytics

Generate a million synthetic events in Hive-style Parquet date partitions. Query the latter half of the dates with DuckDB SQL and with a Polars lazy streaming pipeline. Both paths group by payment rail, preserve exact integer minor-unit arithmetic, and compare row counts, break counts and net gaps. The script fails if totals diverge. See the [recorded benchmark](analytics-results.json).

The default run is a local analytical workload. Partition pruning and column projection are useful at larger volumes. Distributed execution, parallel ingestion and production service-level objectives would require a separate workload and benchmark.

## Technical references

- [scikit-learn model evaluation](https://scikit-learn.org/stable/modules/model_evaluation.html)
- [Polars lazy Parquet scan](https://docs.pola.rs/api/python/stable/reference/api/polars.scan_parquet.html)
- [DuckDB Parquet support](https://duckdb.org/docs/stable/data/parquet/overview)
- [Ollama generation API](https://docs.ollama.com/api/generate)
