"""Render the public project walkthrough from the recorded JSON outputs."""
from html import escape
from pathlib import Path
import json

LAB = Path(__file__).resolve().parent
REPO = "https://github.com/charuBancapp/charubancapp.github.io"


def load(name):
    return json.loads((LAB / name).read_text(encoding="utf-8"))


def table(headers, rows, label):
    head = "".join(f'<th scope="col">{escape(header)}</th>' for header in headers)
    body = "".join(
        "<tr>" + f'<th scope="row">{escape(str(row[0]))}</th>' + "".join(
            f"<td>{escape(str(value))}</td>" for value in row[1:]
        ) + "</tr>"
        for row in rows
    )
    return (f'<div class="table-wrap" role="region" aria-label="{escape(label)}" tabindex="0">'
            f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>")


def link(file, label):
    return f'<a href="{REPO}/blob/main/fintech-ai-lab/{file}">{label}</a>'


def render():
    ml, analytics, rag = (load(name) for name in (
        "model-results.json", "analytics-results.json", "rag-results.json"
    ))
    labels = {
        "prevalence_baseline": "Prevalence baseline", "logistic_regression": "Logistic regression",
        "gradient_boosting": "Gradient boosting", "median_baseline": "Median baseline", "ridge": "Ridge",
    }
    classifiers = table(
        ("Classifier", "Avg. precision", "ROC AUC", "Brier", "Precision", "Recall", "Reviewed"),
        [(labels[name], f"{m['average_precision']:.3f}", f"{m['roc_auc']:.3f}", f"{m['brier_score']:.3f}",
          f"{m['precision']:.1%}", f"{m['recall']:.1%}", f"{m['review_rate']:.1%}")
         for name, m in ml["classification"].items()],
        "Classification metrics",
    )
    regressors = table(
        ("Regressor", "MAE (hours)", "RMSE (hours)", "R²"),
        [(labels[name], f"{m['mae_hours']:.2f}", f"{m['rmse_hours']:.2f}", f"{m['r_squared']:.3f}")
         for name, m in ml["regression"].items()],
        "Regression metrics",
    )
    rails = table(
        ("Payment rail", "Events", "Breaks", "Gap (minor units)"),
        [(r["rail"], f"{r['events']:,}", f"{r['breaks']:,}", f"{r['gap_minor']:,}") for r in analytics["rails"]],
        "Reconciliation by payment rail",
    )
    questions = "".join(
        f"<details><summary>{escape(item['question'])}</summary>"
        f"<p>{escape(item['answer'])}</p></details>" for item in rag["cases"]
    )
    counts = ml["split"]
    delay_rates = ml["analysis"]["exception_rate_by_source_delay"]
    probability = ml["classification"]["logistic_regression"]["example_probability"]
    resolution = ml["regression"]["gradient_boosting"]["example_hours"]
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="Charu Shukla Badeka’s public fintech AI projects in predictive ML, runbook RAG and large-volume settlement analytics.">
<title>Fintech AI &amp; Data Lab | Charu Shukla Badeka</title>
<style>
:root {{ color-scheme:dark; --bg:#101412; --surface:#18201b; --ink:#eef4ee; --muted:#beccc1; --line:#45554a; --accent:#b5efb2; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--ink); font:1rem/1.65 system-ui,sans-serif; }}
.wrap {{ width:min(100% - 2.5rem, 68rem); margin-inline:auto; }}
header {{ border-bottom:1px solid var(--line); padding-block:1rem; }}
nav {{ display:flex; flex-wrap:wrap; gap:.4rem 1.4rem; }}
a {{ color:var(--accent); text-underline-offset:.22em; }}
:focus-visible {{ outline:2px solid var(--accent); outline-offset:.25rem; }}
.hero {{ padding-block:clamp(2.5rem, 7vw, 5rem) 2.4rem; }}
h1,h2,h3,p {{ margin:0 0 .8rem; }}
h1,h2 {{ font-family:Georgia,serif; font-weight:400; line-height:1.13; }}
h1 {{ font-size:clamp(2.8rem, 8vw, 5.4rem); letter-spacing:-.04em; }}
h2 {{ font-size:clamp(2rem, 5vw, 3.1rem); }}
p {{ color:var(--muted); max-width:78ch; }}
section {{ scroll-margin-top:1rem; border-top:1px solid var(--line); padding-block:2.5rem; }}
.links {{ display:flex; flex-wrap:wrap; gap:.5rem 1.2rem; margin:1.1rem 0; }}
.table-wrap {{ overflow:auto; margin:1rem 0 1.5rem; border:1px solid var(--line); border-radius:.5rem; }}
table {{ width:100%; border-collapse:collapse; font-variant-numeric:tabular-nums; }}
th,td {{ padding:.55rem .85rem; text-align:right; white-space:nowrap; }}
th:first-child {{ text-align:left; }}
thead {{ background:var(--surface); }}
tbody tr + tr {{ border-top:1px solid var(--line); }}
details {{ border:1px solid var(--line); border-radius:.45rem; padding:.75rem 1rem; margin-block:.6rem; }}
summary {{ cursor:pointer; }}
details p {{ margin:.65rem 0 .15rem; }}
footer {{ border-top:1px solid var(--line); padding-block:1.4rem; }}
</style>
</head>
<body>
<header><nav class="wrap" aria-label="Project navigation"><a href="./">Technology profile</a><a href="#ml">Predictive ML</a><a href="#rag">Runbook RAG</a><a href="#analytics">Settlement analytics</a></nav></header>
<main class="wrap">
<div class="hero"><h1>Fintech AI &amp; data lab</h1>
<p>Charu Shukla Badeka · Three experiments in applying AI and analytical systems to payments operations. The code is AI-assisted, and the data and runbooks are fictional.</p>
<a href="{REPO}/tree/main/fintech-ai-lab">Source code and run instructions on GitHub</a></div>
<section id="ml"><h2>Settlement exception prediction</h2>
<p>Estimate whether a batch will need exception review and how long it could take to resolve. All features are available at intake. The chronological split used {counts['train']:,} training, {counts['validation']:,} validation and {counts['test']:,} test batches. Thresholds were selected on validation data using an illustrative cost model.</p>
<h3>Classification</h3>
<p>On the holdout, {ml['test_exception_rate']:.1%} of batches had exceptions. Exception rates were {delay_rates['up_to_3h']:.1%} for source delays of up to three hours and {delay_rates['over_3h']:.1%} for longer delays.</p>
{classifiers}
<p>Logistic regression ranked exceptions best in this run. At the selected cutoff it caught about one in four exceptions while sending about 7% of batches for review. That trade-off matters when staffing a review queue.</p>
<h3>Regression</h3>
{regressors}
<p>For one example batch with three retries, a five-hour source delay and cross-border activity, logistic regression estimated a {probability:.0%} exception probability. The boosted regressor estimated {resolution:.1f} hours to resolution. These figures reflect the fictional generator.</p>
<div class="links">{link('settlement_ml.py', 'View model code')}{link('model-results.json', 'View full results')}</div>
</section>
<section id="rag"><h2>Runbook assistant with RAG</h2>
<p>Retrieval ranks fictional runbook passages and displays the source IDs. The optional local generation stage supports small and large language models through Ollama. The public examples show tested retrieval and abstention behavior.</p>
{questions}
<div class="links">{link('runbook_rag.py', 'View RAG code')}{link('rag-results.json', 'View retrieval results')}</div>
</section>
<section id="analytics"><h2>Million-row settlement analytics</h2>
<p>The pipeline generated {analytics['rows_generated']:,} events across {analytics['partitions']} daily Parquet partitions. DuckDB SQL and Polars lazy streaming queried the final half of the dates, starting {analytics['first_selected_day']}, and returned identical totals for all three rails.</p>
{rails}
<p>The files occupied {analytics['files_mib']:.2f} MiB in this synthetic run. Recorded times include DuckDB connection setup and Polars plan construction. Use them as a record of this run.</p>
<div class="links">{link('settlement_analytics.py', 'View analytics code')}{link('analytics-results.json', 'View benchmark results')}</div>
</section>
</main>
<footer><div class="wrap"><a href="./">Back to technology profile</a></div></footer>
</body>
</html>
"""


if __name__ == "__main__":
    (LAB.parent / "ai-projects.html").write_text(render(), encoding="utf-8")
