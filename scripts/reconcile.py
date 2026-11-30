"""Compare baseline and target exports without silently dropping missing documents."""
import argparse
import json
from pathlib import Path

from app.validation import normalized_fields


def index_records(records: list[dict]) -> dict[str, dict]:
    indexed = {row["case_id"]: row for row in records}
    if len(indexed) != len(records):
        raise ValueError("Duplicate case_id in input. Reconciliation requires unique identifiers.")
    return indexed


def reconcile(baseline: list[dict], target: list[dict]) -> dict:
    before, after = index_records(baseline), index_records(target)
    mismatches, matched = [], 0
    for case_id in sorted(set(before) | set(after)):
        if case_id not in before or case_id not in after:
            mismatches.append({"case_id": case_id, "issue": "missing_in_baseline" if case_id not in before else "missing_in_target"})
            continue
        left, right = before[case_id], after[case_id]
        left_fields, right_fields = normalized_fields(left["fields"]), normalized_fields(right["fields"])
        different = [field for field in sorted(set(left_fields) | set(right_fields)) if left_fields.get(field) != right_fields.get(field)]
        if left["document_type"] != right["document_type"]:
            different.append("document_type")
        if different:
            mismatches.append({"case_id": case_id, "issue": "value_mismatch", "fields": different})
        else:
            matched += 1
    return {"baseline_count": len(before), "target_count": len(after), "matched_documents": matched,
            "mismatch_count": len(mismatches), "mismatches": mismatches,
            "note": "Agreement with a baseline is not proof of correctness. Resolve differences against labeled source documents."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("reports/reconciliation.json"))
    args = parser.parse_args()
    report = reconcile(json.loads(args.baseline.read_text()), json.loads(args.target.read_text()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
