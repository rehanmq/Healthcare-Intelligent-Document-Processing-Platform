"""Evaluate extraction BEFORE human corrections on a labeled manifest."""
import argparse
import json
import math
import statistics
import time
from pathlib import Path

from app.config import Settings
from app.extraction import create_provider
from app.validation import normalized_fields, routing_issues

ROOT = Path(__file__).resolve().parents[1]


def macro_f1(expected: list[str], predicted: list[str]) -> float:
    classes = sorted(set(expected) | set(predicted))
    scores = []
    for label in classes:
        tp = sum(a == b == label for a, b in zip(expected, predicted))
        fp = sum(a != label and b == label for a, b in zip(expected, predicted))
        fn = sum(a == label and b != label for a, b in zip(expected, predicted))
        scores.append(2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0)
    return statistics.mean(scores) if scores else 0.0


def evaluate(settings: Settings, manifest_path: Path) -> tuple[dict, list[dict]]:
    cases = json.loads(manifest_path.read_text())
    if not cases:
        raise ValueError("Manifest must contain labeled cases.")
    provider = create_provider(settings)
    expected, predicted, latencies, predictions = [], [], [], []
    correct_fields = total_fields = review_count = successful = 0
    failures = []
    for case in cases:
        started = time.perf_counter()
        try:
            content = (manifest_path.parent / case["file"]).read_bytes()
            extraction = provider.extract(content, Path(case["file"]).suffix.lstrip("."))
            actual = normalized_fields({name: field.value for name, field in extraction.fields.items()})
            kind = extraction.document_type
            review_count += bool(routing_issues(extraction, settings))
            successful += 1
        except Exception:
            # Count failures as wrong predictions rather than excluding them from accuracy.
            actual, kind = {}, "unknown"
            review_count += 1
            failures.append(case["case_id"])
        latencies.append((time.perf_counter() - started) * 1000)
        expected.append(case["document_type"])
        predicted.append(kind)
        gold = normalized_fields(case["fields"])
        # Score populated labeled fields only; missing/missing pairs cannot inflate accuracy.
        for name, value in gold.items():
            if value is not None and value != "":
                total_fields += 1
                correct_fields += actual.get(name) == value
        predictions.append({"case_id": case["case_id"], "document_type": kind, "fields": actual})
    report = {
        "provider": settings.provider, "dataset": manifest_path.name,
        "dataset_size": len(cases), "successful_documents": successful,
        "failed_case_ids": failures,
        "classification_accuracy": sum(a == b for a, b in zip(expected, predicted)) / len(cases),
        "classification_macro_f1": macro_f1(expected, predicted),
        "populated_field_exact_match_accuracy": correct_fields / total_fields if total_fields else None,
        "labeled_populated_fields": total_fields,
        "manual_review_rate": review_count / len(cases),
        "mean_latency_ms": round(statistics.mean(latencies), 2),
        "p95_latency_ms": round(sorted(latencies)[math.ceil(len(latencies) * 0.95) - 1], 2),
        "thresholds": {"classification": settings.classification_threshold, "field": settings.field_threshold},
        "limitations": ["Tiny fictional template dataset; not a production accuracy benchmark.",
                        "Demo uses embedded PDF text, not image OCR.",
                        "Thresholds are demonstration defaults, not calibrated clinical or payer quality gates.",
                        "Metrics use original extraction before reviewer corrections."],
    }
    return report, predictions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["demo", "azure_layout", "azure_custom"], default="demo")
    parser.add_argument("--manifest", type=Path, default=ROOT / "samples/manifest.json")
    parser.add_argument("--output", type=Path, default=Path("reports/evaluation.json"))
    args = parser.parse_args()
    settings = Settings(provider=args.provider)
    report, predictions = evaluate(settings, args.manifest)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    predictions_path = args.output.with_name(args.output.stem + "-predictions.json")
    predictions_path.write_text(json.dumps(predictions, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
