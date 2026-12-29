# Working together without conflicts (3 people, 1 repo)

**Principle: every file has one primary owner at any time.** Shared tasks can add `helpers`; moving ownership uses `factory.py claim`. The factory enforces it, git never has to merge teammates' edits.

| Mechanism | What it prevents |
|---|---|
| `owner` on every task (+ optional `helpers`); `run`/`start`/`ship` refuse anyone else | two members running the same task / paying twice |
| Output globs overlap only on shared tasks (`factory.py check`, run in CI) | two agents writing the same path |
| `factory.py guard` in CI (+ CODEOWNERS), `guard.mode` in `factory.yaml`: `smart` (default) fails on changed **existing** teammate files, warns on **new** files in another's area; `strict` fails on any; `warn` reports only | a PR overwriting another member's delivered work |
| `factory.py claim PDS-nnn [--force]` creates a `claim/...` branch PR that transfers `assignee` + `owner`; `--force` only after agreeing with someone mid-task | waiting on a busy teammate to hand over a ticket |
| `helpers: [id]` in `board/backlog.yaml` lets another member co-edit a task's `outputs` (owner stays accountable) | blocking on one person for a shared task |
| `factory.py start PDS-nnn --force` + `contracts/fixtures/` | waiting on a dependency that is not merged yet |
| State = one JSON file per task (`board/state/Txx.json`), ledger per person | merge conflicts on shared bookkeeping |
| `board/status.md` is generated and git-ignored | conflicts on a summary file |
| `contracts/` + fixtures are frozen; change = PR approved by all three | silent interface drift |
| Fixtures stand in for a teammate's unfinished work | waiting on each other |
| Cross-review: you review *another member's* tasks (T20, T23) | blind spots, bus factor |
| One branch per ticket `feature/PDS-nnn-<slug>`, created from up-to-date `develop` (`git switch develop`, `git pull --rebase`, then `git switch -c <branch>`, or `factory.py start` from `origin/develop`); one PR per ticket | long-lived diverging branches / stale bases |
| `factory.py ship` shows every file and waits for a typed **yes** before commit + push; a second **yes/no** decides whether it auto-opens the PR (auto-filled global-changes summary + checklist) | an agent (or a slip) pushing unreviewed work or opening an unapproved PR |
| Ticket state = one file per ticket (`board/tickets-state/PDS-nnn.json`), written only by the factory | merge conflicts on the board |

## One-time setup
1. Put all three GitHub logins in `factory.yaml` (`team.*.github`) and `.github/CODEOWNERS`.
2. Create `develop` from `main` and protect BOTH: PRs only, require 1 review from another team member (not the author), require the `factory-check` workflow. All work is merged into `develop`.
3. Each person: `echo mohamed > .factory-user` (or `marouani` / `mariem`) and their own credentials — OpenCode users export `OPENCODE_MODEL=provider/model`, Python orchestrator users use their own `ANTHROPIC_API_KEY`. Never share a key or commit it.

## Daily loop (each person)
```bash
git switch develop                                       # fresh develop (gets your teammates' merged work)
git pull --rebase
python orchestrator/factory.py dashboard                 # live board in the browser (leave it open)
python orchestrator/factory.py tickets --mine            # what is READY / waiting on another member
python orchestrator/factory.py start PDS-009             # branch feature/PDS-009-... from develop, ticket -> In Progress
python orchestrator/factory.py run --task T08            # (optional) the agent does the work, nothing is committed
python orchestrator/factory.py ship                      # shows files, YOU type "yes" -> commit + push, ticket -> In Review
# then answer the second question: "yes" auto-opens the PR into develop (global-changes summary + auto-filled
# checklist), "no" prints the GitHub compare link for a manual PR; another member reviews (all boxes visible) and merges
```
With OpenCode, `/factory-next` runs the same steps through the right subagent and stops before git; the human still runs `ship`.
After the merge the ticket becomes **Done** by itself (detected from `develop`); `factory.py done PDS-009` is the manual fallback for the reviewer.
The dashboard of your teammates updates after their next `git fetch` (every 20 s while it runs), because the ticket state travels inside the pushed branch.

## Rules
1. Only edit files under your tasks' `outputs` (or tasks where you are a declared helper). Need a change in another member's area? Comment on their PR, open an issue, or `claim` the ticket first; never "just overwrite it".
2. Interfaces live in `contracts/`. Build against `contracts/fixtures/*.json` until the real producer is merged; then switch the input in a small PR.
3. Shared files (`factory.yaml`, `board/backlog.yaml`, `board/tickets.yaml`, README) change only by small PRs approved by the team; rebase before editing them.
4. A ticket is DONE only when: gate green, PR merged into `develop`, `board/handoffs/Txx.md` present.
5. Blocked > 1 day on a teammate's task? Say it in the daily sync: either add yourself as `helpers` on that task or transfer it with `factory.py claim PDS-nnn`.
6. Re-balance work with `factory.py claim PDS-nnn` (creates the claim PR edits + runs `check`), or edit `owner` in `board/backlog.yaml` + `assignee` in `board/tickets.yaml` in one PR, then `factory.py check`. Claim overlapping tasks together (e.g. `claim PDS-009 PDS-010 PDS-011`) when they share output globs.
7. Before creating any branch manually (ticket, claim, chore, docs), update `develop` first: `git switch develop`, `git pull --rebase`, then `git switch -c <branch>`. Never branch from an old local branch or stale `develop`. `factory.py start` / `claim` already branch from `origin/develop`.

## 10-minute daily sync (copy into chat)
Done yesterday: _ | Doing today: _ | Blocked / need from teammate: _ | Interface change coming: _
