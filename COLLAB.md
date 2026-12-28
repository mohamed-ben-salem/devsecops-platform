# Working together without conflicts (3 people, 1 repo)

**Principle: every file has exactly one owner at any time.** The factory enforces it, git never has to merge teammates' edits.

| Mechanism | What it prevents |
|---|---|
| `owner` on every task; `run` refuses another owner's tasks | two members running the same task / paying twice |
| Output globs never overlap across owners (`factory.py check`, run in CI) | two agents writing the same path |
| `factory.py guard` in CI (+ CODEOWNERS) | a PR touching another member's folders |
| State = one JSON file per task (`board/state/Txx.json`), ledger per person | merge conflicts on shared bookkeeping |
| `board/status.md` is generated and git-ignored | conflicts on a summary file |
| `contracts/` + fixtures are frozen; change = PR approved by all three | silent interface drift |
| Fixtures stand in for a teammate's unfinished work | waiting on each other |
| Cross-review: you review *another member's* tasks (T20, T23) | blind spots, bus factor |
| One branch per ticket `feature/PDS-nnn-<slug>`, created by `factory.py start` from `develop`; one PR per ticket | long-lived diverging branches |
| `factory.py ship` shows every file and waits for a typed **yes** before commit + push | an agent (or a slip) pushing unreviewed work |
| Ticket state = one file per ticket (`board/tickets-state/PDS-nnn.json`), written only by the factory | merge conflicts on the board |

## One-time setup
1. Put all three GitHub logins in `factory.yaml` (`team.*.github`) and `.github/CODEOWNERS`.
2. Create `develop` from `main` and protect BOTH: PRs only, require 1 review from another team member (not the author), require the `factory-check` workflow. All work is merged into `develop`.
3. Each person: `echo mohamed > .factory-user` (or `marouani` / `mariem`) and their own credentials — OpenCode users export `OPENCODE_MODEL=provider/model`, Python orchestrator users use their own `ANTHROPIC_API_KEY`. Never share a key or commit it.

## Daily loop (each person)
```bash
git switch develop && git pull --rebase                  # fresh develop (gets your teammates' merged work)
python orchestrator/factory.py dashboard                 # live board in the browser (leave it open)
python orchestrator/factory.py tickets --mine            # what is READY / waiting on another member
python orchestrator/factory.py start PDS-009             # branch feature/PDS-009-... from develop, ticket -> In Progress
python orchestrator/factory.py run --task T08            # (optional) the agent does the work, nothing is committed
python orchestrator/factory.py ship                      # shows files, YOU type "yes" -> commit + push, ticket -> In Review
# open the pull request feature/PDS-009-... -> develop on GitHub (manual), another member reviews and merges
```
With OpenCode, `/factory-next` runs the same steps through the right subagent and stops before git; the human still runs `ship`.
After the merge the ticket becomes **Done** by itself (detected from `develop`); `factory.py done PDS-009` is the manual fallback for the reviewer.
The dashboard of your teammates updates after their next `git fetch` (every 20 s while it runs), because the ticket state travels inside the pushed branch.

## Rules
1. Only edit files under your tasks' `outputs`. Need a change in another member's area? Comment on their PR or open an issue; never "just fix it".
2. Interfaces live in `contracts/`. Build against `contracts/fixtures/*.json` until the real producer is merged; then switch the input in a small PR.
3. Shared files (`factory.yaml`, `board/backlog.yaml`, `board/tickets.yaml`, README) change only by small PRs approved by the team; rebase before editing them.
4. A ticket is DONE only when: gate green, PR merged into `develop`, `board/handoffs/Txx.md` present.
5. Blocked > 1 day on a teammate's task? Say it in the daily sync, don't work around it.
6. Re-balance work by editing `owner` in the backlog and `assignee` in the tickets (PR), then `factory.py check`.

## 10-minute daily sync (copy into chat)
Done yesterday: _ | Doing today: _ | Blocked / need from teammate: _ | Interface change coming: _
