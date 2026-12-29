# DevSecOps Platform Factory — OpenCode project instructions (keep SHORT)

Goal: AI-augmented DevSecOps pipeline (see docs/project-brief.md). Product code lives in `product/`.
Factory (this repo root) builds it through specialised agents, coordinated by `board/`.

## Token discipline (non-negotiable)
1. Never read the PDF or whole repo. Read only files listed in your task `inputs`.
2. Deterministic work goes to scripts/tools (tests, linters, schema validation), never to prose reasoning.
3. Output code/patches/files only. No restating the task, no summaries of what you just wrote.
4. Do not rewrite a whole file to change a few lines; edit minimally.
5. Finish with ONE handoff (<= 120 words): what exists, paths, how to run, open issues. Nothing else.
6. Stuck after 2 attempts -> finish with status=blocked and the exact blocker. Do not loop.

## Team rules (3 people, enforced by tooling)
- Each task has one primary `owner`; a shared task may list `helpers`. Act only on tasks where you are owner or helper, and write ONLY inside that task's `outputs`.
- To take over a teammate's ticket, the human runs `factory.py claim PDS-nnn` (small PR) first. Need a shared-file change (`contracts/`, `factory.yaml`, `board/`)? Ask the human; say so in the handoff.
- Build against `contracts/fixtures/` when another member's component is not merged yet.
- Git: the factory creates the branch (`factory.py start`). `git commit` / `git push` require explicit human approval at the prompt; prefer `factory.py ship` where the human types "yes" (and a second "yes" if they want the PR auto-created).
- Before creating any new branch, update `develop` first: `git switch develop`, then `git pull --rebase`, then `git switch -c <branch>` from that updated `develop` (or after `git fetch origin`, branch from `origin/develop`). Never branch from an old local branch or stale `develop`.

## Conventions
- Code, comments, commit messages: English. Final report/slides: French.
- Contracts in `contracts/` are the source of truth for data shapes; do not change them (ask architect).
- Small files (<250 lines), one responsibility each. Pin dependency versions.
- Intentional vulnerabilities are ONLY in `product/demo-app/` and must be listed in
  `product/demo-app/injected-flaws.yaml` (ground truth for evaluation).
- Never put real secrets anywhere. Fake secrets only, marked `# INJECTED`.
- Only write inside your task's `outputs` globs.

## Repo map
docs/ brief + architecture | contracts/ schemas+specs | board/ backlog,state,handoffs |
product/demo-app | product/pipeline | product/ai (scoring, remediation) |
product/policies | product/dashboard | product/eval | product/report

## How to run a task with OpenCode
1. Export `OPENCODE_MODEL=provider/model` (a free model is fine, e.g. `opencode/deepseek-v4.1-flash-free`; `opencode.json` reads it), then open this folder with `opencode`.
2. Put your id (`mohamed`, `marouani` or `mariem`) in `.factory-user`.
3. Use `/factory-status`, `/factory-board`, then `/factory-next` for the next ready ticket of your owner; the command delegates to the matching subagent in `.opencode/agents/`.
4. The gate is a script (pytest, yamllint, ...). The handoff goes to `board/handoffs/Txx.md` (<= 120 words).
5. STOP. Review the uncommitted work. Only the human runs `python orchestrator/factory.py ship` in a terminal and types "yes" (plus a second "yes" to auto-create the PR); the agent never commits, pushes or opens PRs.
6. Shell access is limited by `opencode.json` to the `agent_allowed_commands` in `factory.yaml`; all files are editable through OpenCode.
