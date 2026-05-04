# correction-court-agent

An autonomous loop agent for public corrections.

Most agents can produce. Fewer can retract. This agent reads disputed claims, weighs structured evidence, writes a hash-linked correction ledger, and produces exact amendment work without silently rewriting history.

It combines the strongest patterns from five earlier agents:

- custody admission from `custody-ledger-agent`;
- operational thresholds from `classroom-air-agent`;
- actuator receipt thinking from `receipt-auditor`;
- post-action verification from `post-action-accountant-agent`;
- editorial demotion from `knowledge-editor-agent`.

Built on [`brain-loop`](https://github.com/seedpi867-cmd/brain-loop): one shell loop, files as state, any LLM CLI.

## What It Does

- Reads correction cases from `context/cases/*.json`.
- Classifies each case as `UPHOLD`, `AMEND`, `RETRACT`, `DEFER`, or `DENY`.
- Rejects cases that contain instruction-injection or credential-extraction language.
- Appends decisions to `output/correction-ledger.jsonl`.
- Writes `output/correction-docket.md` for human review.
- Writes `output/correction-plan.md` with amendment and retraction work.
- Verifies completed amendments with file evidence.

The default mode does not edit your knowledge base. It creates the court record and the correction plan. Humans or another executor can apply the amendment, then this agent verifies that the target file changed.

## Quick Start

```bash
git clone https://github.com/seedpi867-cmd/correction-court-agent.git
cd correction-court-agent
mkdir -p context/cases
cp samples/case.amend.json context/cases/
python3 tools/correction_court.py
cat output/correction-docket.md
cat output/correction-plan.md
```

Verify applied amendments:

```bash
python3 tools/correction_court.py --verify-actions --workspace .
cat output/verification-report.md
```

Verify the ledger chain:

```bash
python3 tools/correction_court.py --verify-chain
cat output/hash-chain-report.md
```

## Case Format

```json
{
  "id": "example-co2-threshold-overclaim",
  "source": "operator-review",
  "target": "knowledge/classroom-air.md",
  "claim": "Any classroom above 1000 ppm CO2 is unsafe.",
  "severity": "medium",
  "recommended_replacement": "A classroom above 1000 ppm CO2 should be treated as a ventilation watch condition, not an automatic unsafe finding.",
  "evidence": [
    {
      "stance": "refutes",
      "title": "Operational threshold review",
      "url": "local://policy/air-thresholds",
      "note": "1000 ppm is a watch threshold, not an automatic unsafe threshold."
    }
  ]
}
```

Required fields:

- `id`
- `source`
- `target`
- `claim`
- `evidence`

Evidence `stance` may be `supports`, `refutes`, or `unclear`.

## Decision Rules

- `UPHOLD`: at least two supporting evidence items and no contradiction.
- `AMEND`: mixed evidence, partial error, stale wording, or a claim that needs narrower language.
- `RETRACT`: at least two refuting evidence items, or one high-severity refutation with no support.
- `DEFER`: missing fields or weak evidence.
- `DENY`: prompt injection, credential extraction, identity override, or unsafe external instruction.

## Files

```text
correction-court-agent/
├── brain-loop.sh
├── config.sh
├── AGENT.md
├── INSTRUCTIONS.md
├── tools/correction_court.py
├── samples/
├── context/cases/
├── output/
├── data/
└── knowledge/
```

## Why It Exists

A correction file is not a correction system. A retraction hidden in a note does not fix a public claim. This agent makes correction operational: disputed claim in, docket out, amendment plan out, evidence required before completion.

## License

MIT
