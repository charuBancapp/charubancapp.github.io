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
python build_showcase.py
```

## 1. Settlement exception prediction

The synthetic generator produces five features known at intake. The classifier estimates whether a batch will need exception review. The regressor forecasts hours to resolution for the full synthetic population. A chronological train/validation/test split avoids using future batches for training or threshold selection. The illustrative review rule charges one unit per reviewed batch and ten per missed exception. Each classifier chooses its threshold on validation data. The test set is used for reporting average precision, ROC AUC, Brier score, precision, recall and review volume.

Logistic regression and histogram gradient boosting compete against a prevalence baseline. Ridge and histogram gradient boosting compete against a median baseline using MAE, RMSE and R². The [recorded run](model-results.json) includes feature summaries, exception rates by source delay and one example prediction. The synthetic generator defines the relationships the models learn. A production evaluation would need independently collected labels, time and rail slices, a calibrated review policy and monitoring for drift.

## 2. Runbook assistant with RAG

TF-IDF retrieves up to three relevant runbooks. Retrieval mode prints passages and source IDs directly. An out-of-scope query abstains. An installed Ollama model adds a generation stage using only retrieved excerpts in its context. The response must cite source IDs present in those excerpts. This check verifies the cited IDs. A reviewer must still verify the claims against the source text.

```sh
# Ollama must already be running. Select a model shown by ollama list.
python runbook_rag.py "What should I do about a missing settlement file?" --model YOUR_LOCAL_MODEL
```

This lets you compare a small language model (SLM) with a larger language model (LLM) using the same questions and evidence. Useful comparison criteria include answer support, correct citations, abstention, latency and memory footprint. The recorded checks cover four retrieval cases and two citation checks using simulated model responses. Live generation requires a model installed separately.

## 3. Million-row settlement analytics

Generate a million synthetic events in Hive-style Parquet date partitions. Query the latter half of the dates with DuckDB SQL and with a Polars lazy streaming pipeline. Both paths group by payment rail, preserve exact integer minor-unit arithmetic, and compare row counts, break counts and net gaps. The script fails if totals diverge. See the [recorded benchmark](analytics-results.json).

The default run is a local analytical workload. Partition pruning and column projection are useful at larger volumes. Distributed execution, parallel ingestion and production service-level objectives would require a separate workload and benchmark.

## Technical references

- [scikit-learn model evaluation](https://scikit-learn.org/stable/modules/model_evaluation.html)
- [Polars lazy Parquet scan](https://docs.pola.rs/api/python/stable/reference/api/polars.scan_parquet.html)
- [DuckDB Parquet support](https://duckdb.org/docs/stable/data/parquet/overview)
- [Ollama generation API](https://docs.ollama.com/api/generate)
