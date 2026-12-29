# devsecops-platform

AI-augmented DevSecOps platform: contextual vulnerability prioritisation, LLM remediation PRs, and policy-as-code gates (project code PDS-015), built by a production line of AI agents designed to burn as few tokens as possible.

```
 brief ─► ARCHITECT ─► (you approve) ─┬─► APP-BUILDER ──► PIPELINE-ENGINEER ─┐
 (1 page)  contracts/ pre-written     ├─► ML-ENGINEER (scoring, KEV/EPSS) ───┤
                                      ├─► REMEDIATION-ENGINEER (LLM + guardrails) ─► POLICY-ENGINEER
                                      └─► DASHBOARD-DEV ─► EVALUATOR ─► REVIEWER ─► DOC-WRITER (FR report)
 every station:  task card ─► agent ─► deliverables ─► deterministic GATE (tests/lint, 0 tokens) ─► 120-word handoff
```
25 tasks, 8 phases, 11 agents, **3 owners** — Mohamed, Yassine and Mariem (`board/backlog.yaml`). See `COLLAB.md` (no-conflict rules) and `docs/team-plan.md` (who does what, week by week). Each task declares inputs, allowed outputs, required deliverables and a gate.

## Two ways to run it
**A. OpenCode (default; `.opencode/` agents).** Open the folder with `opencode` after exporting `OPENCODE_MODEL=provider/model` (the `model` in `opencode.json` reads `"{env:OPENCODE_MODEL}"`; any registered free model is fine, e.g. `opencode/deepseek-v4.1-flash-free`). `AGENTS.md` is the project constitution; `docs/project-brief.md` is loaded as an extra instruction. Agents live in `.opencode/agents/` (shared by OpenCode and the Python orchestrator) and slash commands in `.opencode/commands/`: `/factory-status`, `/factory-board`, `/factory-next`, `/factory-ship`. One `/factory-next` = one ready ticket of your `.factory-user` (mohamed, marouani/yassine or mariem); the right subagent does the work and stops before git. Review the uncommitted files, then run `python orchestrator/factory.py ship` yourself in a terminal and type **yes**. `opencode.json` auto-allows the safe commands from `agent_allowed_commands` in `factory.yaml`, asks you before any other shell command (including `git commit` / `git push`), and allows file edits; the factory team rules still apply.

**B. Python orchestrator (strict budgets, ledger, retries).**
```bash
pip install -r orchestrator/requirements.txt && export ANTHROPIC_API_KEY=...
echo mohamed > .factory-user          # or marouani / mariem (each person, own API key)
python orchestrator/factory.py status --mine
python orchestrator/factory.py plan | check | guard
python orchestrator/factory.py run --dry-run        # shows model + context size per task, costs nothing
python orchestrator/factory.py run --task T00       # Mohamed runs the architect; merging the PR auto-approves, or ONE member runs:
python orchestrator/factory.py approve T00
python orchestrator/factory.py run                  # next ready task of yours (one ticket per run; then `ship`)
python orchestrator/factory.py report               # token ledger
```
Offline self-tests: `python tests/test_orchestrator.py`, `python tests/test_flex.py` and `python tests/test_tickets.py` (Linux/macOS). CI (`factory-check`) runs `check`, the self-tests and `guard` on every PR.

## Tickets, branches and the live board (Jira-like)
29 tickets (`PDS-001` ... `PDS-029`, details and acceptance criteria in `board/tickets.yaml`) are split between **Mohamed**, **Yassine** and **Mariem**.
Status flow: **To Do -> In Progress -> In Review -> Done**. The factory moves tickets for you:

| You do | The factory does |
|---|---|
| `factory.py start PDS-009` | creates `feature/PDS-009-<slug>` from `origin/develop`, ticket -> **In Progress** |
| `factory.py claim PDS-009 [PDS-010 ...] [--force]` | transfers ticket(s) + task(s) to you on a `claim/...` branch (small PR; teammate review = approval) |
| `factory.py run --task T08` | runs the agent on that branch, leaves the work **uncommitted** for you to review |
| `factory.py ship` | lists every file, asks **yes/no**; on yes: commit + push the branch, ticket -> **In Review**; then asks a second **yes/no** to open the PR automatically with a global-changes summary + auto-filled checklist (answer no to open it on GitHub yourself) |
| open the PR into `develop` on GitHub | automatic on the second **yes**, or manual if you answered no |
| another teammate merges the PR | ticket -> **Done**, detected from `develop` |

**Branch rule (all members):** every new branch starts from up-to-date `develop`: run `git switch develop`, then `git pull --rebase`, then `git switch -c <branch>`. `factory.py start` fetches `origin` and branches from `origin/develop` automatically. Never branch from an old local branch or stale `develop`.

Nothing is committed or pushed without your typed `yes`; `ship` refuses to run without a human at a terminal. Opening the PR is a **separate** human approval (`yes` = auto-create, anything else = manual link); the auto-created PR description lists the global changes (commits, files, diff stats) and auto-fills the checklist (ticket scope, ownership guard, commit refs, ticket In Review, task status), leaving only review + merge for the teammate. Ownership guard (`guard.mode` in `factory.yaml`): `smart` (default) refuses changes to **existing** teammate files but only warns on **new** files in another member's area; `strict` refuses any teammate path; `warn` reports only. Shared tasks can declare `helpers: [id]`; to take over a ticket, use `claim` instead of editing someone else's folder. Waiting on dependencies? Start with `factory.py start PDS-nnn --force` and build against `contracts/fixtures/`.
```bash
python orchestrator/factory.py dashboard            # http://127.0.0.1:8765, live, filters: Everyone / My tickets / Mohamed / Yassine / Mariem
python orchestrator/factory.py tickets --user mariem
python orchestrator/factory.py dashboard --build    # standalone board/dashboard.html (also refreshed after every start/ship/done)
```
`--me mariem` / `FACTORY_USER=mariem` / `.factory-user` all work (`mohamed`, `marouani`/`yassine`, `mariem`; aliases are in `factory.yaml`). Offline test of the whole flow: `python tests/test_tickets.py`.

## How tokens are saved
| Lever | Where |
|---|---|
| PDF condensed once into `docs/project-brief.md`; agents never read it | docs/ |
| Contracts (finding schema, scoring spec) pre-written, so no design debate | contracts/ |
| Model routing: Python orchestrator tiers in `factory.yaml`; OpenCode uses `OPENCODE_MODEL` (free model, e.g. `opencode/deepseek-v4.1-flash-free`) | factory.yaml, opencode.json |
| Prompt caching: AGENTS.md + role prompt is a stable cached prefix (reads cost ~10%) | factory.py |
| Context pack: only the task's `inputs` (<=5 files, truncated); dependencies pass a 120-word handoff, not files | factory.py |
| Old tool results pruned after 3 turns, so history doesn't grow quadratically | `prune()` |
| Gates are scripts (pytest, opa test, yamllint...), not LLM review; missing tool = "unverified", no retry | `run_gates()` |
| Hard caps: per task, per run, max turns, max output/turn; retry plan = same model, same model, then the strong tier once | factory.yaml |
| Chain stops on first failure; retry prompt contains only the last 1500 chars of gate output | `cmd_run()` |
| Sandbox: write only in `outputs`, allowlisted commands, no shell | tools.py |
| One team member approves the architect output, or merging its ticket PR auto-approves it | `approvers` |
| Run refuses a task whose dependencies aren't done, so no tokens are spent on a broken base | `cmd_run()` |
Budget unit = weighted tokens (input + 1.25x cache-write + 0.1x cache-read + 5x output). Tune everything in `factory.yaml`.
Extra savings you can switch on: run the evaluator/doc-writer through the Batch API (-50%), and use a local model for the LLM
remediation agent during development.

## Rules of the factory
- Intentional vulnerabilities live only in `product/demo-app/` and are recorded in `injected-flaws.yaml` (ground truth for the evaluation).
- Report numbers come only from `product/eval/results/*.json`.
- Agents are in English for cheaper prompts; the doc-writer writes the report in French.

## Customising
Change stack defaults (e.g. a .NET service instead of Node) by editing the T00/T01 task titles before running the architect.
Add a task = add an entry to `board/backlog.yaml` (it must have a gate). Add an agent = add `.opencode/agents/<name>.md`.
