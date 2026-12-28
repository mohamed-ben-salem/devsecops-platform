---
description: Prepare a ticket for the human-approved commit and push
---
You must NOT commit or push. Only the human can approve that.
1. Run `git status --short` and the task gate of the current ticket (see `board/backlog.yaml`, `gate`). Report the result in one line.
2. Tell the human to run this in their own terminal:
   `python orchestrator/factory.py ship` and answer `yes` when the file list looks right.
3. After the push the ticket moves to In Review by itself. The pull request into `develop` is opened by the human on GitHub.
