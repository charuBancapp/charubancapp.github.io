"""Render the public project walkthrough from the recorded JSON outputs."""
from html import escape
from pathlib import Path
import json
from statistics import median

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


def render_ollama():
    run = load("ollama-results.json")
    review = load("ollama-review.json")
    cases = run["cases"]
    answerable = [case for case in cases if case["expected_sources"]]
    rows = []
    for model, metadata in run["models"].items():
        responses = [case["responses"][model] for case in answerable]
        required_ids = sum(
            set(case["expected_sources"]) == set(response["citation_ids"])
            for case, response in zip(answerable, responses)
        )
        complete = sum(review["cases"][case["id"]][model]["content_complete_supported"] for case in answerable)
        gated = sum(response["shown_mode"] == "local_generation" for response in responses)
        no_sla = review["cases"]["missing-sla"][model]["correct_abstention"]
        rows.append((
            model, metadata["quantization_level"], f"{required_ids}/{len(responses)}",
            f"{complete}/{len(responses)}", f"{gated}/{len(responses)}",
            "Yes" if no_sla else "No", f"{metadata['median_warm_request_seconds']:.2f} s",
        ))
    scorecard = table((
        "Ollama model", "Quantization", "Correct source IDs", "Complete supported content",
        "Passed citation gate", "Model abstained on missing SLA", "Median warm request",
    ), rows, "Small and large Ollama model comparison")
    details = []
    for case in cases:
        evidence = "".join(f"<li><strong>{escape(item['id'])}</strong> {escape(item['text'])}</li>" for item in case["evidence"])
        sources = f"<ul>{evidence}</ul>" if evidence else "<p>No passage met the retrieval threshold.</p>"
        answers = []
        for model, response in case["responses"].items():
            raw = response["raw_answer"]
            text = escape(raw) if raw else ("Model was skipped before generation." if raw is None else "No answer text returned.")
            citations = ", ".join(response["citation_ids"]) or "None"
            app = ("Displayed the model answer." if response["shown_mode"] == "local_generation"
                   else "Displayed an insufficient-evidence response.")
            finding = escape(review["cases"][case["id"]][model]["note"])
            answers.append(
                f'<div class="model-answer"><h3>{escape(model)}</h3><p class="raw-answer">{text}</p>'
                f"<p><strong>Source IDs</strong> {escape(citations)}. {app}</p><p><strong>Review</strong> {finding}</p></div>"
            )
        details.append(
            f"<details><summary>{escape(case['question'])}</summary>{sources}"
            f'<div class="model-pair">{"".join(answers)}</div></details>'
        )
    return f"""<section id="ollama"><h2>Small vs. large models in Ollama</h2>
<p>Qwen2.5 0.5B and 7B ran through Ollama {escape(run["ollama_version"])} on a GitHub Actions CPU runner. Both received the same questions, retrieved passages and generation settings. Six cases had answers in the fictional runbooks. A seventh asked for an exact SLA the runbooks did not specify, and an unrelated question stopped before generation.</p>
{scorecard}
<p>{escape(review['summary'])}</p>
<p>Correct source IDs measure whether the answer named the expected passage. The citation gate checks IDs against the retrieved evidence. The grounded review also checks whether every required point was present and the cited passage supported all substantive claims. Times are medians over seven requests per model after warm-up on one {escape(run["platform"])} CPU host. This small, single-run comparison does not establish production performance.</p>
<h3>Compare every answer with its evidence</h3>
{"".join(details)}
<div class="links">{link('benchmark_rag.py', 'View benchmark code')}{link('ollama-results.json', 'View raw responses and settings')}{link('ollama-review.json', 'View per-answer scores')}<a href="{escape(review['run_url'], quote=True)}">View the GitHub Actions run</a></div>
</section>"""


def render_claim_verification():
    run = load("ollama-claim-results.json")
    review = load("ollama-claim-review.json")
    cases = run["cases"]
    answerable = [case for case in cases if case["expected_sources"]]
    count = len(answerable)
    rows = []
    for model in run["models"]:
        responses = [case["responses"][model] for case in answerable]
        before = sum(item["shown_mode"] == "local_generation" for item in responses)
        after = sum(item["verified"]["shown_mode"] == "verified_extraction" for item in responses)
        full = review["complete_and_cited"][model]
        legacy_time = median(item["seconds"]["total_duration"] for item in responses)
        updated_time = median(item["verified"]["total_seconds"] for item in responses)
        rows.append((model, f"{before}/{count} → {after}/{count}",
                     f"{full['before']}/{count} → {full['after']}/{count}",
                     f"{legacy_time:.2f} s → {updated_time:.2f} s"))
    scorecard = table(("Model", "Cited answers shown", "Complete, supported and cited", "Median request"),
                      rows, "Original to verified results")
    examples = []
    for case in cases:
        panels = []
        for model, response in case["responses"].items():
            baseline = response["shown_answer"]
            raw = response["raw_answer"]
            withheld = (f'<p class="raw-answer"><strong>Withheld model draft</strong><br>{escape(raw)}</p>'
                        if raw and raw != baseline else "")
            updated = response["verified"]["shown_answer"]
            panels.append(f'''<div class="model-answer"><h3>{escape(model)}</h3>
<p class="raw-answer"><strong>Before</strong><br>{escape(baseline)}</p>{withheld}
<p class="raw-answer"><strong>After</strong><br>{escape(updated)}</p></div>''')
        documents = "".join(f"<li><strong>{escape(item['id'])}</strong> {escape(item['text'])}</li>"
                            for item in case["evidence"])
        evidence = f"<ul>{documents}</ul>" if documents else "<p>No passage met the retrieval threshold.</p>"
        examples.append(f"<details><summary>{escape(case['question'])}</summary>{evidence}"
                        f"<p>{escape(review['notes'][case['id']])}</p>"
                        f'<div class="model-pair">{"".join(panels)}</div></details>')
    fixtures = run["claim_gate_regressions"]
    passes = sum(item["verified_displayed"] == item["expected_verified_displayed"] for item in fixtures)
    return f'''<section id="claim-verification"><h2>Claim-level citation verification</h2>
<p>The updated Ollama path selects sentence IDs from retrieved passages. The app validates each ID and prints the exact source sentence with its citation. When no passage is retrieved, or a question asks for an exact duration absent from the evidence, the app abstains before generation.</p>
{scorecard}
<p>The paired run used both Qwen2.5 models on the same six answerable questions, with the same runbooks, settings and GitHub Actions CPU runner. The table reports original → verified results. The completeness score checks both required points, factual support and the expected citation.</p>
<p>The original 7B answer for an ageing exception cited the right runbook but omitted reviewer assignment. The verified answer includes it. The original 0.5B draft invented a one-minute SLA during this rerun. Both verified paths abstained without invoking a model.</p>
<p>All {passes} of {len(fixtures)} regression fixtures passed. The original gate accepted invented or reversed wording when it carried a real citation. The verified path rejects such text and displays only approved source sentences. A model can still select an incomplete or irrelevant passage, so relevance and coverage are scored separately.</p>
<h3>Read the original and verified answers</h3>
{"".join(examples)}
<div class="links">{link('ollama-claim-results.json', 'Raw paired results')}{link('ollama-claim-review.json', 'Answer review')}{link('test_claim_gate.py', 'Regression tests')}<a href="{escape(review['run_url'], quote=True)}">Ollama benchmark run</a></div>
</section>'''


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
.model-pair {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%, 18rem),1fr)); gap:1rem; }}
.model-answer {{ background:var(--surface); border-radius:.45rem; padding:1rem; }}
.model-answer h3 {{ overflow-wrap:anywhere; }}
.raw-answer {{ white-space:pre-wrap; overflow-wrap:anywhere; }}
footer {{ border-top:1px solid var(--line); padding-block:1.4rem; }}
</style>
</head>
<body>
<header><nav class="wrap" aria-label="Project navigation"><a href="./">Technology profile</a><a href="#ml">Predictive ML</a><a href="#rag">Runbook RAG</a><a href="#claim-verification">Claim verification</a><a href="#analytics">Settlement analytics</a></nav></header>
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
<p>Retrieval ranks fictional runbook passages and displays their source IDs. The examples below show retrieval without generation. <a href="#claim-verification">Compare the original and verified Ollama answers.</a></p>
{questions}
<div class="links">{link('runbook_rag.py', 'View RAG code')}{link('rag-results.json', 'View retrieval results')}</div>
</section>
{render_claim_verification()}
{render_ollama()}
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
