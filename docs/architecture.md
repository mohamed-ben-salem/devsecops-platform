# PDS-015 Architecture (v1)

Status: Accepted (T00). Scope: minimum design that lets all agents build in parallel.
Source of truth for data shapes: `contracts/finding.schema.json`, `contracts/scoring-spec.md`.
Decisions and rejected options: `docs/adr.md`.

## 1. System at a glance

```
developer commit/PR
      |
      v
GitHub Actions  ci.yml
  [1] build images (3 svcs)          [2] scanners (parallel)
      Semgrep | Trivy fs/image | Gitleaks | Checkov (TF + K8s) | Syft+Grype | Cosign
      |
      v  raw tool reports -> normaliser -> UnifiedFinding[] (findings.json)
      |
      +--> SARIF aggregation (security-results.sarif) --> GitHub code scanning + DefectDojo
      +--> SBOM CycloneDX per service --> Cosign sign + attest
      |
      v
scoring engine  (EPSS/KEV loaders + rule baseline + optional XGBoost exploit model)
  findings.scored.json  (enrichment filled)
      |
      v
POLICY GATE 1 (CI): Conftest/OPA on manifests + quality gate on scored findings (+ exceptions)
      |
      pass -> publish evidence, history, metrics        fail -> pipeline blocks, PR red
      |
      v
remediation agent (on main / nightly): top scored findings -> LLM -> guarded draft PR
      -> same ci.yml runs on the PR -> green => human reviews & merges

deploy to kind/k3s (Terraform/OpenTofu + kubectl/Helm)
      |
      v
POLICY GATE 2 (admission): Kyverno verifies Cosign signature, image rules, exceptions
```

## 2. Demo application (product/demo-app)

| Service | Exposure | Criticality | Reachability notes | Role |
|---|---|---|---|---|
| `web-gateway` | internet | 4 | reachable from internet | Public entry point; serves UI/API proxy; calls `orders-api`; exposes `/health`. |
| `orders-api` | internal | 4 | reachable from gateway | Order CRUD; stores orders (in-cluster DB or SQLite); calls `payments` to charge. |
| `payments` | internal | 5 | reachable from orders-api | Payment processing stub; holds the payment token/secret handling (fake secrets marked `# INJECTED`). |

Runtime: each service = one small ASP.NET Core **.NET 10 LTS** (latest patch) minimal API app; `web-gateway`
also serves a **React + Ant Design** SPA built with Vite (`frontend/dist`) and proxies `/api` to `orders-api`.
NuGet packages are pinned in `packages.lock.json`; each service has a Dockerfile (`dotnet build`/`dotnet test`
gates). Deployed to kind via Terraform/OpenTofu (namespace, deployments, services, network policies) in
`product/demo-app/terraform/`. Intentional flaws are ONLY in `product/demo-app/` and every one is listed in
`product/demo-app/injected-flaws.yaml` (ground truth for evaluation).

Context file: `product/demo-app/asset-context.yaml` maps each service to `exposure`
(internet|internal|none), `criticality` (1-5) and optional `reachable` (true|false|unknown).

## 3. Repository / component layout

| Path | Component | Owner task area | Key outputs |
|---|---|---|---|
| `docs/` | brief, architecture, ADRs | architect | this file, `adr.md` |
| `contracts/` | schemas + fixtures (immutable without architect) | architect | `finding.schema.json`, `scoring-spec.md`, `fixtures/` |
| `board/`, `orchestrator/`, `factory.yaml` | factory coordination | human/planner | backlog, handoffs |
| `product/demo-app/` | 3 ASP.NET Core .NET 10 microservices + React/Ant Design gateway UI, Dockerfiles, Terraform, K8s manifests, `injected-flaws.yaml`, `asset-context.yaml` | app-builder | buildable images, flaws |
| `product/pipeline/` | scanner configs, normaliser, SARIF, SBOM+signing, DefectDojo import, workflow steps | pipeline-engineer | `findings.json`, `security-results.sarif`, SBOMs, `timings.json` |
| `.github/workflows/` | GitHub Actions entry points (`ci.yml`, `remediation.yml`) | pipeline-engineer | CI runs, PR checks |
| `product/ai/scoring/` | EPSS/KEV loaders, asset context, rule scorer, ML model, CLI | ml-engineer | `findings.scored.json` |
| `product/ai/remediation/` | LLM client, prompt/redaction, diff guardrails, PR opener | remediation-engineer | draft PRs, `ai-runs.json` |
| `product/policies/` | Conftest/OPA Rego, Kyverno ClusterPolicies, `exceptions.yaml` | policy-engineer | allow/block decision |
| `product/dashboard/` | history-driven exporter, Grafana dashboard + provisioning | dashboard-dev | Prometheus metrics, Grafana JSON |
| `product/eval/` | benchmark + MTTR/acceptance/overhead/AI-risk scripts | evaluator | `results/*.json` |
| `product/report/` | French final report, slides, demo script | doc-writer | report from `results/` |

Python components are independent installable packages (`pip install -e product/ai/scoring`,
etc.) with pinned deps in their own `pyproject.toml`; package names `pds_scoring`,
`pds_remediation`, `pds_pipeline`, `pds_eval`, `pds_dashboard`. No cross-imports between
components: everything crosses a file/CLI/HTTP boundary listed below.

## 4. CI artifacts (shared interface, `artifacts/` in the workflow run)

| File | Producer | Consumer |
|---|---|---|
| `artifacts/raw/<tool>.json` | scanners | normaliser |
| `artifacts/findings.json` | normaliser (`pds_pipeline`) | SARIF, DefectDojo, scoring, eval |
| `artifacts/findings.scored.json` | scoring CLI | Conftest gate, remediation, dashboard, eval |
| `artifacts/security-results.sarif` | SARIF aggregator | GitHub code scanning, DefectDojo |
| `artifacts/sbom/<service>.cdx.json` (+ `.sig`/attestation) | Syft + Cosign | Grype, Kyverno verify, audit |
| `artifacts/timings.json` | workflow | overhead evaluation |
| `history/<run_id>.json` | workflow summary step (main only) | dashboard exporter, MTTR/acceptance eval |
| `product/eval/results/*.json` | eval scripts | `product/report/` |

CLI contracts (stable flags so agents can build in parallel):
- scoring: `python -m pds_scoring score --findings IN --context YAML --out OUT [--model PATH]`
- remediation: `python -m pds_remediation run --findings SCORED --repo-root . --out-dir OUT [--dry-run]`
- eval: `python -m pds_eval <benchmark|mttr|acceptance|overhead|ai-risks> --in ... --out JSON`

## 5. Pipeline stages (ci.yml)

| # | Stage | Tool | Raw -> UnifiedFinding mapping |
|---|---|---|---|
| 1 | SAST | Semgrep (C# rules incl. `p/owasp-top-ten` + custom rules) | tool=semgrep, category=sast, rule_id=check_id, file/line, severity from rule metadata |
| 2 | SCA (deps) | Trivy fs (NuGet `packages.lock.json`, npm `package-lock.json`, config) | tool=trivy, category=sca, cve, package, installed/fixed version, cvss |
| 3 | Secrets | Gitleaks (`--redact`) | tool=gitleaks, category=secret, file/line; secret value NEVER stored |
| 4 | IaC | Checkov on Terraform | tool=checkov, category=iac, rule_id=check id, file/line |
| 5 | K8s manifests | Checkov `--framework kubernetes` (or Trivy config) | tool=checkov, category=k8s, rule_id, file/line |
| 6 | Image build + scan | docker build; Trivy image; Syft SBOM + Grype on SBOM | tool=trivy/grype, category=container/sca |
| 7 | SBOM + signing | Syft (CycloneDX JSON), Cosign sign + attest (key pair; private key = CI secret, public key pinned in Kyverno) | not a finding |
| 8 | Normalise | `pds_pipeline.normalizer` | validates every record against `contracts/finding.schema.json`; dedup by fingerprint |
| 9 | SARIF | aggregator converts UnifiedFinding[] to SARIF 2.1.0 (all categories, one file) | uploaded as artifact + code scanning |
| 10 | DefectDojo | import `findings.json` (or SARIF) via API, reimport per service/type; skipped cleanly if `DD_TOKEN` absent | findings tracked |
| 11 | Score | `pds_scoring` | fills `enrichment` (schema-validated) |
| 12 | Gate 1 | Conftest/OPA | see §7 |
| 13 | Publish | history summary, timings, PR comment table (top 10 by priority) | dashboard/eval inputs |

Normalisation rules: `fingerprint = sha256(tool|rule_id|location|package)[:16]` where location is
`file:line` for SAST/secret/IaC/k8s and `file` (or `service`) for SCA/container; package is
`""` when absent. Same fingerprint across runs = same issue (used for dedup and MTTR).
`first_seen` is set on first appearance and preserved from history; `resolved_at` is set by
the eval/history step when a fingerprint disappears from a later main run. `service` is derived
from the repo path/mapping in `product/pipeline/service-map.yaml` (or `infra`).

## 6. Contextual scoring engine (product/ai/scoring)

Implements `contracts/scoring-spec.md` exactly:
- Loaders: `epss` (FIRST EPSS CSV snapshot, cached, pinned copy in repo for offline/reproducible
  runs) and `kev` (CISA KEV JSON snapshot, pinned). Refresh script updates snapshots; missing
  EPSS -> 0.05, missing KEV -> false.
- Rule baseline (v1, deterministic, always available): formula from spec, produces
  `priority_score` (0-100), `priority` bucket, and `explanation` strings (top factors, e.g.
  `"in_kev"`, `"epss=0.42"`, `"exposure=internet"`, `"criticality=5"`, `"reachable=true"`).
  KEV + non-`none` exposure floors score at 90.
- ML model (v2, optional): gradient boosting (`xgboost` or `scikit-learn` HistGradientBoosting)
  trained on public features (cvss vector, cwe, age, vendor/product, epss history), seeded,
  time-based split; model artifact + metadata (hash, seed, training date) committed under
  `product/ai/scoring/models/`. At scoring time it replaces `exploit` with model probability;
  missing model falls back to v1. Non-CVE findings use rule-based `base` + `ctx` only.
- Reachability: static/manual per service in `asset-context.yaml` (`reachable`), default
  `unknown` for new findings.
- CLI validates input and output against the schema; never mutates fields other than
  `enrichment`.

## 7. Policy gates and exceptions (product/policies)

Gate 1 — CI (Conftest/OPA, `conftest test`):
- Manifest policies (input: rendered K8s YAML + Terraform): deny `:latest`/missing digest,
  privileged/root containers, missing resource limits, plaintext secrets in env, wildcard RBAC.
- Quality gate (input: `findings.scored.json`): deny if any `priority == critical`, or `high`
  with `in_kev == true`, or unsigned/unverified image artifact, unless a valid exception matches.
- Exceptions (`product/policies/exceptions.yaml`): each entry = `fingerprint` or rule+resource
  selector, `justification`, `approver`, `ticket`, `expires` (ISO date), `scope` (`ci`/`admission`/`both`).
  Gate fails on expired, missing approver, or unknown fields; decision output lists
  matched exception ids for traceability.

Gate 2 — Admission (Kyverno ClusterPolicy on kind):
- `verify-image-signatures` (Cosign public key + attestation check, image digest pinned),
  restrict registries to the project registry/local build, disallow privileged/root/latest,
  require labels + resource limits.
- Exceptions are generated from `exceptions.yaml` into `PolicyException` resources by a script
  (`product/policies/kyverno/render-exceptions.sh`), so one file is the single source; expired
  exceptions are rejected by Conftest before rendering.
- Demo: deploy unsigned image -> blocked (validate mode); sign image with Cosign (or apply
  justified, non-expired exception) -> allowed. Audit mode logs denials for Prometheus/Grafana.

## 8. LLM remediation agent (product/ai/remediation)

Flow: select up to N scored findings with `priority` in {critical, high} (default 3 per run,
SCA fixed-version bumps in `.csproj`/`packages.lock.json` + allowlisted C#/IaC rules) -> build minimal prompt (finding fields,
file excerpt, no secret values) -> LLM call -> parse unified diff -> guardrails -> branch
`fix/ai-<fingerprint>` + commit + draft PR with explanation and finding link.
LLM client: provider/model from `OPENCODE_MODEL` (or `PDS_LLM_BASE_URL`/`PDS_LLM_API_KEY`),
`--mock`/`PDS_LLM_MOCK=1` replays deterministic fixture responses so tests/eval run offline.

Guardrails (all logged to `product/eval/results/ai-runs.json`):
1. Redaction: secret values and `.env`/key files are never sent; gitleaks findings are
   transformed (no match text). Only repo-relative paths + finding metadata leave the machine.
2. Patch validation: diff must apply cleanly to clean tree; only paths inside `product/demo-app/`
   allowlist; max files (5) and lines (200) changed; no dependency install or code execution.
3. Slopsquatting check: every added/changed package must already exist in the package registry
   (NuGet / npm; pinned allowlist / registry lookup with network guard); no brand-new direct dependency
   unless present in an allowlist file; lockfiles (`packages.lock.json`, `package-lock.json`) regenerated
   by the package manager in CI, not taken from LLM output; version must match `fixed_version` or be a published version.
4. No secrets in generated diff (gitleaks scan of the patch); no CI config / workflow / policy
   edits; no `product/policies/exceptions.yaml` edits.
5. PR is draft; merge requires human approval; the standard `ci.yml` plus
   `remediation-guard` check must pass before the PR is marked ready. Agent never commits to
   protected branches and never merges.
6. Bounded loop: max 3 retries per finding, then status `failed` recorded.

Acceptance metric: PR merged AND the finding `fingerprint` disappears from the next main run.

## 9. Dashboard and evaluation

- History: each main-branch run appends `history/<run_id>.json` (counts per priority/service,
  open fingerprints, new/resolved, PR events, `timings.json`). Single append-only source for
  metrics; DefectDojo remains the detailed tracker.
- Dashboard (`product/dashboard`): Prometheus exporter reads `history/` and `ai-runs.json` and
  serves `pds_open_findings_total{priority,service}`, `pds_kev_open_total`,
  `pds_mttr_hours` (median/histogram), `pds_fix_acceptance_rate`,
  `pds_ai_prs_total{outcome}`, `pds_stage_duration_seconds{stage}`,
  `pds_noise_reduction_ratio`. `docker compose` stack (exporter + Prometheus + Grafana) with
  provisioned datasource and dashboard JSON (`product/dashboard/grafana/`).
- Evaluation (`product/eval`): benchmark on `findings.scored.json` vs CVSS-only baseline
  (ground truth `injected-flaws.yaml` + KEV labels): recall@5/10/20, NDCG@k, noise reduction =
  `1 - (#critical+high contextual / #critical+high CVSS-only)`, plus MTTR, accepted-fix rate,
  build-time overhead from `timings.json`, AI-risk stats (wrong fixes, hallucinated packages
  blocked, redaction violations). All results as JSON under `product/eval/results/`.
- Report (`product/report`): French report/slides/demo script built only from `results/*.json`.

## 10. Parallel-work rules

- Build against `contracts/fixtures/findings.sample.json` and `contracts/`; do not wait for
  another component. Write only in your task's `outputs`.
- Shared-file changes (`contracts/`, `exceptions.yaml` schema, artifact names above) go through
  the architect; additive fields only, never breaking `finding.schema.json`.
- Everything must run offline/mockable: pinned snapshots, `--mock` LLM, local kind; CI needs no
  paid service (DefectDojo import and LLM calls are skipped when credentials are absent).
