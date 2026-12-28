# Scoring spec (v1)
Input: UnifiedFinding[] + `asset-context.yaml` (per service: exposure, criticality 1-5) -> same findings + `enrichment`.

## Baseline (rule-based, always available, deterministic)
```
base   = max(cvss/10, severity_default)            # 0..1
exploit= 1.0 if in_kev else epss                    # 0..1 (epss missing -> 0.05)
ctx    = 0.5*exposure_w + 0.3*crit/5 + 0.2*reach_w  # exposure: internet=1, internal=.5, none=.1 ; reach: true=1, unknown=.5, false=.1
score  = 100 * (0.25*base + 0.45*exploit + 0.30*ctx)
if in_kev and exposure != none: score = max(score, 90)
priority: >=80 critical | >=60 high | >=35 medium | else low
```
## ML model (v2)
Gradient boosting on public features (cvss vector, cwe, age, vendor/product, epss-history, kev label as target proxy or exploit label).
Seeded, evaluated on a time-based split. Context multiplies the model's exploit probability in place of `exploit` above.
Non-CVE findings (secrets, IaC, SAST) use rule-based `base` + `ctx` only.

## Evaluation (must be reproducible, JSON output)
Compare CVSS-only ranking vs contextual ranking against ground truth (`product/demo-app/injected-flaws.yaml`) and KEV labels:
recall@k (k=5,10,20), NDCG@k, noise reduction = 1 - (#critical+high contextual / #critical+high CVSS-only).
