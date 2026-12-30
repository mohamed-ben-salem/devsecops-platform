# PDS-015 — Architecture Decision Records

Format: Context, Decision, Alternatives rejected, Consequences, Status.
`Reversibility` = cost for the team to undo the decision later (`costly` = > 1 day of rework).

---

## ADR-01 — GitHub Actions as CI/CD platform
- Status: Accepted | Reversibility: costly
- Context: monorepo on GitHub; need per-commit parallel scans, PR checks, artifacts, secrets store, scheduled jobs.
- Decision: one workflow `ci.yml` (scans, normalise, score, gate, publish) plus `remediation.yml`; thin YAML calling pinned CLI tools/scripts under `product/pipeline/`.
- Alternatives rejected: GitLab CI (extra account/mirror, no benefit); Jenkins (self-hosted burden, not "boring" for a 3-person team).
- Consequences: workflows must stay thin so logic is testable locally; credit minutes bounded by caching and a single aggregate job.
- Status: Accepted.

## ADR-02 — Semgrep for SAST
- Status: Accepted | Reversibility: cheap
- Context: need customisable SAST on .NET/C# services, local + CI, fast, free tier, SARIF/JSON output.
- Decision: Semgrep with C# rules (including `p/owasp-top-ten`) and a small custom rule set for the injected flaws; JSON raw -> UnifiedFinding `category=sast`.
- Alternatives rejected: Bandit (Python only, fewer rule packs), CodeQL (heavy, licence/queries slower to tune), SonarQube (server to host).
- Consequences: rules pinned by version/image tag; findings mapped via normaliser, never consumed raw downstream.

## ADR-03 — Trivy for SCA and container scanning
- Status: Accepted | Reversibility: cheap
- Context: need dependency (lockfile) and image vulnerability scanning with CVSS/CVE/fixed version, usable in CI and local.
- Decision: Trivy `fs` for NuGet (`packages.lock.json`), npm (`package-lock.json`) and config, and `trivy image` for built images; raw JSON -> `category=sca` / `category=container`.
- Alternatives rejected: Grype alone (we keep it for SBOM scan), Snyk (paid, account), Dependency-Track (extra server; DefectDojo already tracks).
- Consequences: Trivy DB cached in CI; output normalised; severity mapped to the schema enum.

## ADR-04 — Gitleaks for secret detection
- Status: Accepted | Reversibility: cheap
- Context: detect injected fake secrets; must never leak real secret material into reports, SARIF, or LLM prompts.
- Decision: Gitleaks with `--redact`, JSON output; normaliser stores only file/line/rule, never the match text (`category=secret`).
- Alternatives rejected: TruffleHog (extra verified-secret network calls, noisier), GitHub secret scanning (not usable locally / on private repos without licence).
- Consequences: findings cannot show the secret value; remediation for secrets is manual rotation guidance only.

## ADR-05 — Checkov for IaC and Kubernetes manifest checks
- Status: Accepted | Reversibility: cheap
- Context: need Terraform IaC checks and K8s manifest checks with one tool producing structured output.
- Decision: Checkov for Terraform (`category=iac`) and `--framework kubernetes` for demo manifests (`category=k8s`); JSON -> UnifiedFinding.
- Alternatives rejected: tfsec/Trivy config only (weaker K8s coverage), Kubesec/KubeLinter (K8s only), OPA-only (authoring every control is slower).
- Consequences: Checkov pin via pip in a dedicated step; duplicated coverage with Trivy config is acceptable but deduped by fingerprint only when tool+rule match (kept as separate tools).

## ADR-06 — Syft + Grype for SBOM generation and SBOM-based scanning
- Status: Accepted | Reversibility: cheap
- Context: deliverable requires signed SBOM; SBOM must be scannable independently of image layers.
- Decision: Syft emits CycloneDX JSON per service image into `artifacts/sbom/`; Grype scans that SBOM and its findings merge with Trivy container findings after normalisation.
- Alternatives rejected: Trivy-only SBOM (loses independent SBOM scan deliverable), cdxgen (slower, Node-focused), SPDX (CycloneDX has better Cosign/attestation tooling).
- Consequences: two container scanners overlap; dedup by fingerprint when same CVE+package (tool kept in fingerprint, so overlap is reported as distinct tools).

## ADR-07 — Cosign for image signing (key-based, local)
- Status: Accepted | Reversibility: costly
- Context: must sign images/SBOM and have Kyverno verify them on a local kind cluster without depending on internet OIDC.
- Decision: Cosign key pair: private key in CI/agent secret (`COSIGN_KEY`, never in repo), public key committed in `product/policies/kyverno/`; sign image digest + attest SBOM (`cosign attest`); Kyverno `verifyImages` with the public key requires digest-pinned references.
- Alternatives rejected: keyless OIDC signing (needs network/Fulcio/Rekor at runtime, flaky offline), no signing (fails objective 1/4).
- Consequences: key rotation is manual; demo/laptop use a dedicated throwaway key pair generated once, documented in `product/policies/README`.

## ADR-08 — OPA/Conftest for the CI gate and Kyverno for admission control
- Status: Accepted | Reversibility: costly
- Context: objective 4 needs a CI quality gate and Kubernetes admission control with justified, traced exceptions; they sit at different layers.
- Decision: Conftest (Rego) in CI on manifests and `findings.scored.json`; Kyverno ClusterPolicy in kind for admission (signature verification, privileged/root/latest/limits rules); exceptions live in one `product/policies/exceptions.yaml` consumed by both (Conftest directly, Kyverno via rendered `PolicyException` resources).
- Alternatives rejected: OPA Gatekeeper for admission only (two Rego codebases, but weaker image verification), Kyverno-only (no manifest checks before cluster, no risk-score gate), single gate (misses either build-time or run-time blocking).
- Consequences: two policy languages (Rego + Kyverno YAML) to maintain; exception registry is the single audit trail (approver, ticket, expiry); expired exceptions fail closed.

## ADR-09 — DefectDojo as vulnerability tracker (secondary to local history)
- Status: Accepted | Reversibility: expensive to migrate data, cheap to replace (isolated behind importer)
- Context: unified findings need a tracker with dedup, reimport, and MTTR-style lifecycle; dashboard must work even if DefectDojo is slow/offline.
- Decision: pipeline imports `findings.json`/SARIF into DefectDojo via API (per service, reimport idempotent, skipped when `DD_TOKEN` absent); the dashboard and eval read the append-only `history/<run_id>.json` produced in CI, not the DefectDojo API.
- Alternatives rejected: DefectDojo as dashboard source (runtime coupling, API limits, nonexistent in PR runs), GitLab issues/CSV (weak dedup/reimport).
- Consequences: DefectDojo runs locally via docker compose for demo; no CI run depends on it for pass/fail; two views of the same data must agree on fingerprints.

## ADR-10 — Python + scikit-learn/XGBoost for exploit-probability model
- Status: Accepted | Reversibility: cheap
- Context: need a reproducible, seeded ML component as v2 of scoring and a deterministic v1 baseline.
- Decision: Python 3.11+; scoring package uses pure-Python rule scorer plus an optional gradient-boosting model (XGBoost if it installs cleanly, otherwise scikit-learn HistGradientBoosting) trained by a script, committed as a small artifact with metadata (seed, split, hash); CLI defaults to v1 and enables the model via flag.
- Alternatives rejected: deep learning/LLM for scoring (not reproducible, overkill), pickled pipeline without version metadata (un-auditable), sklearn-only if xgboost available (both accepted behind one interface).
- Consequences: pinned versions; offline training on a small public dataset; v1 baseline never depends on the model so CI is deterministic.

## ADR-11 — LLM provider via `OPENCODE_MODEL` with a mockable client
- Status: Accepted | Reversibility: cheap
- Context: remediation agent needs an LLM, the team uses free models and wants CI/tests without network or paid keys; AI-risk analysis must be repeatable.
- Decision: one thin `LLMClient` in `product/ai/remediation` configured by `OPENCODE_MODEL` (`provider/model`, free tiers allowed) or `PDS_LLM_BASE_URL`/`PDS_LLM_API_KEY`; `PDS_LLM_MOCK=1` replays fixture responses; provider/model name, prompt hash, and response hash are logged per run.
- Alternatives rejected: hardcoding one vendor SDK (lock-in, cannot test offline), local Ollama-only (heavy for CI runners, though supported through the same base-URL path), hosted paid API required (cost for a student project).
- Consequences: prompts are provider-agnostic plain text; swapping models never touches guardrails; mock fixtures are the regression suite for guardrails.

## ADR-12 — kind + Terraform/OpenTofu for local Kubernetes and infrastructure
- Status: Accepted | Reversibility: cheap
- Context: need a reproducible local cluster for admission control and demo, plus Terraform/OpenTofu IaC for Checkov.
- Decision: kind cluster; Terraform/OpenTofu (OpenTofu preferred, Terraform CLI compatible) creates namespace, deployments, services, network policies; scripts under `product/demo-app/` do create/deploy/destroy; K8s manifests committed and also rendered for Conftest/Checkov.
- Alternatives rejected: k3s in VM (heavier setup on Windows laptops), minikube (driver inconsistencies), no IaC (fails deliverable), Helm-first (extra templating layer; plain manifests are easier to policy-check).
- Consequences: image loading `kind load docker-image`; Terraform provider version pinned; demo script requires Docker + kind + Terraform/OpenTofu installed.

## ADR-13 — Prometheus + Grafana for the tracking dashboard
- Status: Accepted | Reversibility: cheap
- Context: need open-vulns, MTTR, and fix-acceptance-rate tracking over pipeline history with a standard, demo-friendly stack.
- Decision: a small Python exporter (`product/dashboard`) reads `history/` and `ai-runs.json` and exposes Prometheus metrics; Prometheus scrapes it; Grafana dashboard JSON and datasource are provisioned as code; runs via docker compose.
- Alternatives rejected: Grafana direct DB queries / DefectDojo API panels (brittle, hard to reproduce), static Markdown report only (not a live dashboard), custom web dashboard (time sink).
- Consequences: metric names in architecture.md §9 are the contract; history files must be committed/archived per main run for trends.

## ADR-14 — UnifiedFinding + stable fingerprint as the single cross-component contract
- Status: Accepted | Reversibility: costly
- Context: six tools, scoring, eval, remediation, dashboard and DefectDojo must agree on one finding identity without each reading raw tool formats.
- Decision: `contracts/finding.schema.json` is the only finding shape downstream; normaliser validates every record; `fingerprint = sha256(tool|rule_id|location|package)[:16]`; changes are additive and go through the architect.
- Alternatives rejected: per-tool native handling everywhere (N×M coupling, drift), SARIF as the internal model (lossy: no EPSS/priority/package fields needed by scoring and MTTR).
- Consequences: normaliser must be updated when scanners are added; fingerprint formula cannot change after history is collected (would reset MTTR); price of changing later is a full re-baseline = costly.

## ADR-15 — Component boundary: files + CLI + pinned Python packages, no shared code
- Status: Accepted | Reversibility: cheap
- Context: three people must build scoring, remediation, pipeline, policies, dashboard and eval in parallel without merge conflicts.
- Decision: each component is its own pip-installable package in its own directory with pinned dependencies; cross-component exchange is only via files in `artifacts/` / `history/` / `product/eval/results/` and the CLI signatures in architecture.md §4; no imports across components.
- Alternatives rejected: single shared Python package (import coupling, ownership conflicts, concurrent edits), microservices/REST between components (deployment and testing overhead for a student demo).
- Consequences: some duplication (e.g. schema-validation helper); accepted to keep parallel work unblocked; contract tests per component validate outputs against `contracts/finding.schema.json`.

## ADR-16 — Single exception registry for both policy gates
- Status: Accepted | Reversibility: cheap
- Context: exception workflow must be justified, traced, and expire; both CI (Conftest) and admission (Kyverno) need the same exceptions.
- Decision: `product/policies/exceptions.yaml` is the only place exceptions are declared (target fingerprint or rule+resource, justification, approver, ticket, expires, scope); Conftest validates it and enforces it; a render script turns admission-scoped entries into Kyverno `PolicyException` resources at deploy time; expired or unapproved entries are hard failures.
- Alternatives rejected: separate exception lists per gate (drift, no single audit trail), annotations on manifests (bypasses review trail), no expiry (exceptions become permanent).
- Consequences: changing an exception requires a reviewed PR to the registry; expiry dates force re-justification during the project lifetime.

## ADR-17 — .NET 10 LTS microservices + React/Ant Design for the demo app
- Status: Accepted | Reversibility: cheap
- Context: the team is comfortable with C#; we want realistic enterprise-style microservices and a modern UI without hand-written CSS, while keeping SAST/SCA/container findings and offline-reproducible builds.
- Decision: three ASP.NET Core services on **.NET 10 LTS** (latest patched 10.0.x, base images pinned by digest); `web-gateway` serves a **React + Ant Design** SPA built with Vite; NuGet packages are pinned with `packages.lock.json`, frontend deps with `package-lock.json`. The runtime stays patched; intentional flaws are injected in C# code and deliberately pinned vulnerable NuGet packages, all registered in `injected-flaws.yaml`.
- Alternatives rejected: .NET 8 (support ended 10 Nov 2026, no more security patches); Python/Flask + plain HTML (less polished UI, misses the team's C# experience); React with custom CSS only (more UI work for an inconsistent result).
- Consequences: T01/T02/T05 gates add `dotnet build` and a Node/Vite build step; Trivy scans NuGet/npm lockfiles and images; Semgrep uses C# rules. Never rely on an outdated runtime to create findings.
