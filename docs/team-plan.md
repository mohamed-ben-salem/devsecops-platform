# Team plan (proposal, compress or stretch to your real deadline)

Split by area so the three tracks meet only at clean interfaces (finding schema, scored-findings schema, PR workflow).

| | **Mohamed - Platform / DevSecOps** (10 tasks) | **Yassine - AI / Scoring & Remediation** (7 tasks) | **Mariem - Policy, Metrics & Evaluation** (8 tasks) |
|---|---|---|---|
| Builds | Architecture (T00), demo app + K8s + Terraform (T01-03), scanners/CI/SBOM/signing/DefectDojo (T04-07), report A + merge/demo script (T21, T22) | EPSS/KEV loaders, contextual scorer, ML model (T08-10); guardrails, remediation agent + PR workflow (T12-14); cross-review of platform work (T20) | Rego CI gate + Kyverno + exceptions + block/allow demo (T15-17); benchmark vs CVSS (T11); dashboard (T18); evaluation harness (T19); cross-review of AI work (T23); report part B (T24) |
| Reviews | PR reviews for teammates | Mohamed's platform work (T20) | Yassine's AI work (T23) |
| Report | Partie A + final merge and demo script (T21, T22) | — | Partie B: results + AI risks (T24) |
| Natural fit | CI/CD, infra, security tooling | ML, LLM | Policy-as-code, metrics, evaluation |

Manual tickets: PDS-026 + PDS-027 (Mohamed), PDS-028 + PDS-029 (Yassine); PDS-001/T00 needs one team member's approval (merging its PR auto-approves).
Swap anything you like by editing `owner` in `board/backlog.yaml` and `assignee` in `board/tickets.yaml`, then run `python orchestrator/factory.py check`.

## Timeline (relative weeks)
| Week | Mohamed | Yassine | Mariem | Sync point |
|---|---|---|---|---|
| 1 | T00 architect (one approval), T01 app, T04 normalizer | T08 loaders, T12 guardrails start on day 1 (no dependency, fixtures), then T09 | T15 Rego gate, T18 dashboard start, T16 admission + exceptions | T00 approved by one member |
| 2 | T02 K8s, T03 Terraform, T05 CI | T09 scorer, T10 ML model, T13 remediation agent | T16 finish, T17 block/allow demo, T18 dashboard | `findings.sample.json` replaced by real normalizer output |
| 3 | T06 SBOM+sign, T07 DefectDojo | T13 finish, T14 PR workflow | T11 benchmark, T19 evaluation harness | T05 merged -> unlocks T14; T01 merged -> unlocks T11 |
| 4 | T21 report part A (after T17, T20) | T20 review of Mohamed's platform | T19 finish, T23 review of Yassine's AI, T24 report part B | T06,T17 -> unlocks T20; T10,T13 -> unlocks T23 |
| 5 | T22 merge report + demo script | PDS-028 LLM setup, support | T24 finish | T19,T23 -> unlocks T24 |
| 6 | rehearse the demo (PDS-029) | rehearse the demo (PDS-029) | rehearse the demo (PDS-029) | all gates green on develop |

## Cross-person dependencies (all visible with `factory.py plan`)
T00->T09,T18 | T01->T11 | T05->T14 | T06,T17->T20 | T20->T21 | T10,T13->T23 | T23->T24 | T24->T22
