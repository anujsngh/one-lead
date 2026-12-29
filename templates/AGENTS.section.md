<!-- one-lead:begin v0.2.0 -->
## Working with a second agent

Claude Code and Codex take turns leading this project. Only the lead edits. A hook
enforces this. Details and commands: docs/one-lead.md.

If your prompt says "You are the helper", read .handoff/brief.md, answer only what it
asks, and skip the rest of this section. Never call another agent, commit, merge or
push. Edit only if the brief says "Edits allowed", and only the files it lists.

### Who leads
- Run lead status to see who leads.
- If you don't lead, run lead take <claude or codex, whichever you are> before you
  edit. If it is refused, stop. To approve the takeover, the user can run
  lead claim <your agent name> in their own terminal.
- After taking over, do the checks it prints, then continue from the next step in
  HANDOFF.md.
- Never work around a blocked command, and never change the switch record yourself.

### While you lead
- Start each session by reading HANDOFF.md, then run git status and git log -5.
- Update HANDOFF.md as soon as something would be lost if you stopped now: a plan for
  a change across several files, a decision, a discovery, a rejected approach, a
  failed test, a started job. Don't commit just for this.
- Commit finished, tested work, staging only the files you changed.
- Run lead usage before a large task and after each commit. Go by your most-used
  window:
  - Below 80%: work normally.
  - 80% to 95%: keep working, save HANDOFF.md after every step, and start only steps
    you can finish.
  - 95% or more: finish the step, commit tested work, then update HANDOFF.md with that
    commit's hash and any deleted files. Run lead give <other agent> "reason", then
    stop and tell the user.
  - If that window resets within 30 minutes, or the other agent is out too, save
    HANDOFF.md and wait instead.
- If usage is unknown, say so. Don't guess.

### Asking the other agent
- Ask before a risky or hard-to-reverse design decision, when a bug has survived two
  attempts, and before merging a substantial change. Don't ask about small things.
- At most two rounds per question. Check its claims before you rely on them.
- If it is at 80% usage or more, ask the user first.
<!-- one-lead:end -->
