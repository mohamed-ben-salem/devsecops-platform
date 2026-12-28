# PDS-015 — condensed brief (agents read THIS, never the PDF)
Title: AI-augmented DevSecOps pipeline: contextual vulnerability prioritisation, automated remediation, policy-as-code gates.
Supervisor: Houssem Hermessi. Team: Mohamed Ben Salem, Mohamed Yassine Marouani (INGTA-4-SE-B). SESAME, FTA, 2026-27.

## What
Demo app (2-3 containerised microservices) on local Kubernetes (kind/k3s). On every commit the pipeline runs SAST, SCA, secrets,
IaC/K8s checks, image scan, generates + signs an SBOM, aggregates results as SARIF. A contextual scoring engine
(EPSS-based or trained exploit-probability model + exposure, asset criticality, reachability + CISA KEV) ranks risk by real priority.
An LLM agent opens remediation PRs for the most critical issues; PRs must pass the pipeline before merge.
Policy-as-code (OPA/Conftest or Kyverno) allows/blocks deployment, with justified, traced exceptions.

## Objectives
1. Secure CI/CD (GitHub Actions or GitLab CI): SAST, SCA, secrets, IaC, containers, SBOM, signing; unified results (SARIF, DefectDojo).
2. Contextual scoring vs CVSS-only baseline (e.g. does it surface KEV-listed flaws at the top?).
3. LLM remediation agent; PRs auto-validated by the pipeline.
4. Policies: CI quality gate + Kubernetes admission control.
5. Measure: noise reduction, MTTR, accepted-fix rate, build-time overhead. Analyse AI risks: wrong fixes, hallucinated packages
   (slopsquatting), secrets leaked to the model.

## Expected deliverables
Demo repo with intentionally injected flaws | documented CI/CD with unified reports + signed SBOM | AI prioritisation module +
remediation agent producing PRs | policies + block-then-allow demo | tracking dashboard (open vulns, MTTR, acceptance rate) +
quantified evaluation report. Suggested visual: pipeline with security stages, AI layer, policy gate.

## Stack
Git, GitHub Actions/GitLab CI, Docker, kind/k3s, Terraform/OpenTofu, Semgrep, Trivy, Syft/Grype, Gitleaks, Checkov, Cosign,
OPA/Conftest or Kyverno, DefectDojo, Python (scikit-learn/XGBoost), LLM (API or local), EPSS + CISA KEV, Prometheus + Grafana.
