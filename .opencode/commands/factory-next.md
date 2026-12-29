---
description: Run the next ready factory task via the right subagent (cheap, file-based handoffs)
---
0. Identity = contents of `.factory-user` (mohamed|marouani|mariem). Only touch tasks where you are `owner` or a declared `helpers`. To take over a teammate's ticket, the human runs `python orchestrator/factory.py claim PDS-nnn` (small claim PR) first; never edit another member's folder directly. The human must first update `develop` in their own terminal: `git switch develop`, `git pull --rebase`, then create any branch from that updated `develop` (`git switch -c <branch>`); never branch from an old local branch or stale `develop`.
1. Run `python orchestrator/factory.py status --mine` and pick the first READY task (or $ARGUMENTS if given).
2. Create the branch and move the ticket: `python orchestrator/factory.py start <PDS-key of that task>` (it fetches `origin` and branches from `origin/develop`, then sets In Progress). Find the key with `python orchestrator/factory.py tickets --mine`.
3. Read that task's entry in `board/backlog.yaml` (only that entry) and its `inputs`.
4. Delegate to the subagent named in `agent` with: task id, inputs, outputs, deliverables, gate. Do NOT paste file contents; the subagent reads files itself.
5. Run the task `gate` command. If it fails, send ONLY the last 40 lines of output back to the same subagent once. If it fails again, mark BLOCKED.
6. Write `board/state/<id>.json` ({status, gate, owner}) and the handoff to `board/handoffs/<id>.md`. Run `python orchestrator/factory.py status`.
7. STOP. Never run `git commit`, `git push` or open a PR. Tell the human: "Review the changes, then run `python orchestrator/factory.py ship <key>` in your terminal and type yes (then answer the second question if you want the PR created automatically)." Reply with one line.
