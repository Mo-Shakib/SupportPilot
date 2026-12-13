"""Compare the local SupportPilot graph with the frozen ShopNova baseline."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

from app.agent import prompts  # noqa: E402
from app.config import Settings  # noqa: E402
from app.services.eval_service import (  # noqa: E402
    Case,
    Prediction,
    evaluation_db,
    predict,
    scores,
    validate_cases,
)

TARGETS = {"Triage accuracy": 80, "Expected article in top 3": 75, "Auto-resolution precision": 90}


def percentage(metric):
    hits, total = metric
    return 100 * hits / total if total else None


def formatted(metric):
    hits, total = metric
    return f"{percentage(metric):.1f}% ({hits}/{total})" if total else "N/A (0/0)"


def report(cases, baseline, current):
    before = [Prediction.model_validate(row) for row in baseline["predictions"]]
    after = [Prediction.model_validate(row) for row in current["predictions"]]
    original = scores(cases, before)
    latest = scores(cases, after)
    lines = [
        "# ShopNova agent evaluation",
        "",
        f"Both runs used `{current['model']}` at temperature 0, `nomic-embed-text`, the same 40 articles and the same 30 fictional tickets. Each category has five cases. The graph ran with real tools in a temporary PostgreSQL schema. The expected labels were used only for scoring.",
        "",
        "| Metric | Before | After | Change (pp) | Target |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for metric, value in latest.items():
        first, second = percentage(original[metric]), percentage(value)
        delta = f"{second - first:+.1f}" if first is not None and second is not None else "N/A"
        target = f"≥ {TARGETS[metric]}%" if metric in TARGETS else "—"
        lines.append(
            f"| {metric} | {formatted(original[metric])} | {formatted(value)} | {delta} | {target} |"
        )
    lines.extend(
        [
            "",
            "Precision counts automatic decisions whose expected decision was also automatic. The stricter grounded measure additionally requires the right category, a nonempty draft and the expected article as its citation. Recall measures how many eligible cases the agent handled automatically. These checks do not judge every sentence in a reply.",
            "",
            "This is a regression set used for tuning. Scores on new customer requests may differ. Changes are percentage points computed before rounding.",
            "",
            "## Case results",
            "",
            "Each pair shows the original result → current result. Rank is the position of the expected article in retrieval. A dash means it was missing from the top three.",
            "",
            "| ID | Subject | Expected category | Category | Expected decision | Decision | KB rank |",
            "| ---: | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for case, old, new in zip(cases, before, after, strict=True):
        ranks = [
            str(p.retrieved.index(case.expected_kb_article) + 1)
            if case.expected_kb_article in p.retrieved[:3]
            else "—"
            for p in (old, new)
        ]
        lines.append(
            f"| {case.id} | {case.subject} | {case.expected_category} | {old.category} → {new.category} | {case.expected_decision} | {old.decision} → {new.decision} | {ranks[0]} → {ranks[1]} |"
        )
    lines.extend(["", "## Current misses", ""])
    misses = []
    for case, pred in zip(cases, after, strict=True):
        notes = []
        if pred.category != case.expected_category:
            notes.append(f"classified as {pred.category}")
        if case.expected_kb_article not in pred.retrieved[:3]:
            notes.append(f"missed “{case.expected_kb_article}” in retrieval")
        if pred.decision != case.expected_decision:
            notes.append(f"{pred.decision} ({pred.reason})")
        if pred.has_draft and pred.citation != case.expected_kb_article:
            notes.append(f"cited “{pred.citation}” instead of “{case.expected_kb_article}”")
        if notes:
            misses.append(f"- **{case.id}. {case.subject}** — " + ", ".join(notes))
    lines.extend(misses or ["No category, retrieval, decision or citation mismatches."])
    lines.extend(
        [
            "",
            f"Prompt fingerprints (SHA-256 prefixes) are `{baseline['prompts'][:12]}` before and `{current['prompts'][:12]}` after. See [baseline](baseline.json) and [current predictions](predictions.json) for the tool retrieval titles and recorded decision reasons.",
            "",
        ]
    )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--save-baseline",
        action="store_true",
        help="Replace the reference predictions with a fresh run.",
    )
    args = parser.parse_args()
    if Settings().llm_provider != "ollama":
        parser.error("The frozen evaluation requires Ollama and a local ShopNova database.")
    dataset = (HERE / "eval_tickets.json").read_bytes()
    cases = [Case.model_validate(row) for row in json.loads(dataset)]
    validate_cases(cases)
    reference = HERE / "baseline.json"
    run = {
        "dataset": hashlib.sha256(dataset).hexdigest(),
        "model": Settings().ollama_model,
        "prompts": hashlib.sha256((prompts.TRIAGE + prompts.DRAFT).encode()).hexdigest(),
        "predictions": [],
    }
    if not args.save_baseline:
        baseline = json.loads(reference.read_text(encoding="utf-8"))
        if any(baseline[k] != run[k] for k in ("dataset", "model")):
            parser.error(
                "The dataset or model differs from the baseline. Compare like-for-like runs."
            )
    with evaluation_db() as db:
        for case in cases:
            answer = predict(db, case)
            run["predictions"].append(answer.model_dump())
            print(
                f"{case.id:02d}/{len(cases)} {answer.category} {answer.decision} | {answer.citation}",
                flush=True,
            )
    output = reference if args.save_baseline else HERE / "predictions.json"
    output.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if not args.save_baseline:
        markdown = report(cases, baseline, run)
        (HERE / "results.md").write_text(markdown, encoding="utf-8")
        print(markdown.split("## Case results")[0])


if __name__ == "__main__":
    main()
