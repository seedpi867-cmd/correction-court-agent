# Correction Plan

## example-co2-threshold-overclaim

Decision: `AMEND`

Amend claim to: A classroom above 1000 ppm CO2 should be treated as a ventilation watch condition, not an automatic unsafe finding.

Verification:
- `file_exists` knowledge/classroom-air.md
- `file_contains` knowledge/classroom-air.md

## example-false-election-call

Decision: `RETRACT`

Retract this claim unless new evidence is supplied: The race was definitely won before counting was complete.

Verification:
- `file_exists` blog/example-election-post.md
- `file_not_contains` blog/example-election-post.md
