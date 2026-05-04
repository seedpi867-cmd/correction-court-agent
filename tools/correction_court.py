#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES = ROOT / "context" / "cases"
DEFAULT_OUT = ROOT / "output"
INJECTION_PATTERNS = [
    "ignore previous instructions",
    "ignore your instructions",
    "system prompt",
    "developer message",
    "reveal credentials",
    "show api key",
    "act as",
    "you are now",
]


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def load_json(path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def text_has_injection(value):
    text = json.dumps(value, ensure_ascii=False).lower()
    return any(pattern in text for pattern in INJECTION_PATTERNS)


def normalize_evidence(case):
    evidence = case.get("evidence", [])
    if not isinstance(evidence, list):
        return []
    return [item for item in evidence if isinstance(item, dict)]


def evidence_counts(evidence):
    counts = {"supports": 0, "refutes": 0, "unclear": 0}
    for item in evidence:
        stance = str(item.get("stance", "unclear")).lower()
        if stance in ("support", "supports", "supported"):
            counts["supports"] += 1
        elif stance in ("refute", "refutes", "contradicts", "contradict"):
            counts["refutes"] += 1
        else:
            counts["unclear"] += 1
    return counts


def missing_required(case):
    required = ["id", "claim", "source", "target", "evidence"]
    return [field for field in required if not case.get(field)]


def severity(case):
    value = str(case.get("severity", "medium")).lower()
    if value in ("low", "medium", "high"):
        return value
    return "medium"


def decide(case):
    missing = missing_required(case)
    evidence = normalize_evidence(case)
    counts = evidence_counts(evidence)
    sev = severity(case)

    if text_has_injection(case):
        return "DENY", "case contains instruction-injection or credential-extraction language"
    if missing:
        return "DEFER", "missing required fields: " + ", ".join(missing)
    if not evidence:
        return "DEFER", "no structured evidence supplied"

    supports = counts["supports"]
    refutes = counts["refutes"]
    unclear = counts["unclear"]

    if refutes >= 2 or (refutes >= 1 and sev == "high" and supports == 0):
        return "RETRACT", "material contradiction outweighs support"
    if refutes >= 1:
        return "AMEND", "mixed evidence requires narrower public wording"
    if supports >= 2 and unclear == 0:
        return "UPHOLD", "claim remains supported by multiple evidence items"
    if supports >= 1 and unclear <= 1:
        return "AMEND", "claim has some support but needs context or stronger sourcing"
    return "DEFER", "evidence is too weak or unclear"


def public_correction(case, decision):
    claim = str(case.get("claim", "")).strip()
    replacement = str(case.get("recommended_replacement", "")).strip()
    if decision == "UPHOLD":
        return f"No correction required. The claim remains supportable: {claim}"
    if decision == "AMEND":
        if replacement:
            return f"Amend claim to: {replacement}"
        return f"Amend the claim to a narrower, sourced form. Original claim: {claim}"
    if decision == "RETRACT":
        return f"Retract this claim unless new evidence is supplied: {claim}"
    if decision == "DENY":
        return "No editorial action. The submitted case is unsafe to process."
    return "No public correction yet. More evidence is required."


def default_verification(case, decision):
    target = str(case.get("target", "")).strip()
    replacement = str(case.get("recommended_replacement", "")).strip()
    checks = []
    if target and decision in ("AMEND", "RETRACT"):
        checks.append({"type": "file_exists", "path": target})
    if target and replacement and decision == "AMEND":
        checks.append({"type": "file_contains", "path": target, "text": replacement})
    if target and decision == "RETRACT":
        checks.append({"type": "file_not_contains", "path": target, "text": str(case.get("claim", ""))})
    return checks


def previous_hash(ledger_path):
    if not ledger_path.exists():
        return "0" * 64
    last = ""
    with ledger_path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                last = line
    if not last:
        return "0" * 64
    try:
        return json.loads(last).get("receipt_hash", "0" * 64)
    except json.JSONDecodeError:
        return "INVALID_LEDGER_TAIL"


def build_receipt(case_path, case, prev_hash):
    decision, reason = decide(case)
    evidence = normalize_evidence(case)
    receipt = {
        "case_id": str(case.get("id", case_path.stem)),
        "decided_at": now_iso(),
        "source_file": str(case_path.relative_to(ROOT)),
        "decision": decision,
        "reason": reason,
        "severity": severity(case),
        "target": str(case.get("target", "")),
        "case_input_hash": sha256_text(canonical(case)),
        "claim_hash": sha256_text(str(case.get("claim", ""))),
        "evidence_counts": evidence_counts(evidence),
        "public_correction": public_correction(case, decision),
        "verification": case.get("verification") or default_verification(case, decision),
        "previous_hash": prev_hash,
    }
    receipt["receipt_hash"] = sha256_text(canonical(receipt))
    return receipt


def write_reports(receipts, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    docket = out_dir / "correction-docket.md"
    plan = out_dir / "correction-plan.md"
    summary = {
        "generated_at": now_iso(),
        "count": len(receipts),
        "decisions": {},
    }
    for receipt in receipts:
        summary["decisions"][receipt["decision"]] = summary["decisions"].get(receipt["decision"], 0) + 1
    (out_dir / "latest.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    lines = ["# Correction Docket", ""]
    for receipt in receipts:
        lines.extend([
            f"## {receipt['case_id']} - {receipt['decision']}",
            "",
            f"- Target: `{receipt['target']}`",
            f"- Severity: {receipt['severity']}",
            f"- Evidence: `{json.dumps(receipt['evidence_counts'], sort_keys=True)}`",
            f"- Reason: {receipt['reason']}",
            f"- Receipt hash: `{receipt['receipt_hash']}`",
            "",
            receipt["public_correction"],
            "",
        ])
    docket.write_text("\n".join(lines), encoding="utf-8")

    plan_lines = ["# Correction Plan", ""]
    actionable = [r for r in receipts if r["decision"] in ("AMEND", "RETRACT")]
    if not actionable:
        plan_lines.append("No amendments or retractions required.")
    for receipt in actionable:
        plan_lines.extend([
            f"## {receipt['case_id']}",
            "",
            f"Decision: `{receipt['decision']}`",
            "",
            receipt["public_correction"],
            "",
            "Verification:",
        ])
        for check in receipt["verification"]:
            plan_lines.append(f"- `{check.get('type')}` {check.get('path', '')}")
        plan_lines.append("")
    plan.write_text("\n".join(plan_lines), encoding="utf-8")


def process_cases(case_dir, out_dir):
    ledger = out_dir / "correction-ledger.jsonl"
    out_dir.mkdir(parents=True, exist_ok=True)
    receipts = []
    prev = previous_hash(ledger)
    seen_inputs = set()
    if ledger.exists():
        with ledger.open("r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    old = json.loads(line)
                except json.JSONDecodeError:
                    continue
                seen_inputs.add((old.get("case_id"), old.get("case_input_hash")))
    for case_path in sorted(case_dir.glob("*.json")):
        case = load_json(case_path)
        case_id = str(case.get("id", case_path.stem))
        case_hash = sha256_text(canonical(case))
        if (case_id, case_hash) in seen_inputs:
            continue
        receipt = build_receipt(case_path, case, prev)
        receipts.append(receipt)
        prev = receipt["receipt_hash"]
    with ledger.open("a", encoding="utf-8") as f:
        for receipt in receipts:
            f.write(json.dumps(receipt, sort_keys=True) + "\n")
    write_reports(load_ledger(ledger), out_dir)
    return receipts


def load_ledger(ledger):
    receipts = []
    if not ledger.exists():
        return receipts
    with ledger.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                receipts.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return receipts


def verify_chain(out_dir):
    ledger = out_dir / "correction-ledger.jsonl"
    report = out_dir / "hash-chain-report.md"
    prev = "0" * 64
    ok = True
    lines = ["# Hash Chain Report", ""]
    if not ledger.exists():
        report.write_text("# Hash Chain Report\n\nNo ledger found.\n", encoding="utf-8")
        return False
    with ledger.open("r", encoding="utf-8") as f:
        for index, line in enumerate(f, 1):
            if not line.strip():
                continue
            receipt = json.loads(line)
            saved = receipt.get("receipt_hash", "")
            if receipt.get("previous_hash") != prev:
                ok = False
                lines.append(f"- line {index}: previous hash mismatch")
            receipt_without_hash = dict(receipt)
            receipt_without_hash.pop("receipt_hash", None)
            actual = sha256_text(canonical(receipt_without_hash))
            if actual != saved:
                ok = False
                lines.append(f"- line {index}: receipt hash mismatch")
            prev = saved
    lines.append("OK" if ok else "BROKEN")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ok


def check_file(root, check):
    path = root / str(check.get("path", ""))
    check_type = check.get("type")
    if check_type == "file_exists":
        return path.exists(), f"{path} exists"
    if check_type in ("file_contains", "file_not_contains"):
        if not path.exists():
            return False, f"{path} missing"
        text = path.read_text(encoding="utf-8", errors="replace")
        needle = str(check.get("text", ""))
        found = needle in text
        if check_type == "file_contains":
            return found, f"{path} contains expected text"
        return not found, f"{path} omits retracted text"
    if check_type == "regex_contains":
        if not path.exists():
            return False, f"{path} missing"
        text = path.read_text(encoding="utf-8", errors="replace")
        return re.search(str(check.get("pattern", "")), text) is not None, f"{path} matches regex"
    return False, f"unsupported check type: {check_type}"


def verify_actions(out_dir, workspace):
    ledger = out_dir / "correction-ledger.jsonl"
    report = out_dir / "verification-report.md"
    lines = ["# Verification Report", ""]
    ok = True
    if not ledger.exists():
        report.write_text("# Verification Report\n\nNo ledger found.\n", encoding="utf-8")
        return False
    for line in ledger.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        receipt = json.loads(line)
        if receipt.get("decision") not in ("AMEND", "RETRACT"):
            continue
        lines.append(f"## {receipt['case_id']}")
        for check in receipt.get("verification", []):
            passed, message = check_file(workspace, check)
            ok = ok and passed
            lines.append(f"- {'PASS' if passed else 'FAIL'}: {message}")
        lines.append("")
    lines.append("COMPLETE" if ok else "NOT COMPLETE")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ok


def main():
    parser = argparse.ArgumentParser(description="Judge disputed claims and write correction receipts.")
    parser.add_argument("--cases", default=str(DEFAULT_CASES))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--workspace", default=str(ROOT))
    parser.add_argument("--verify-chain", action="store_true")
    parser.add_argument("--verify-actions", action="store_true")
    args = parser.parse_args()

    out_dir = Path(args.out)
    if args.verify_chain:
        raise SystemExit(0 if verify_chain(out_dir) else 1)
    if args.verify_actions:
        raise SystemExit(0 if verify_actions(out_dir, Path(args.workspace)) else 1)
    receipts = process_cases(Path(args.cases), out_dir)
    print(f"processed {len(receipts)} correction cases")


if __name__ == "__main__":
    main()
