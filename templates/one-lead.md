# Two agents, one lead

How Claude Code and Codex share this project. The short rules are in `AGENTS.md`.

## Commands

| Command | What it does |
| --- | --- |
| `lead status` | Shows who leads and the last five switches |
| `lead usage` | Shows how much of both plans is used |
| `lead doctor` | Checks the script, both hooks, the sign-ins and this project, and says what to fix |
| `lead give codex "reason"` | Claude hands over. Refused if `HANDOFF.md` is older than a changed file, doesn't name the latest commit and any deleted files, or Codex is out of usage |
| `lead take codex` | Codex takes over. Works after a handover, or when Claude is out of usage |
| `lead claim codex` | The user runs this in their own terminal to make Codex the lead. Agents that don't lead can't run it |

Each works the other way round with `claude`. The record is `.git/one-lead-record/lead.log`. It belongs to this working copy, is never committed, and survives `git clean`.

A Git repository inside this project counts as part of it, and so do its worktrees, unless it has its own `one-lead` section in `AGENTS.md`. `lead give` and `lead take` list uncommitted work in those and in other worktrees. `HANDOFF.md` isn't checked against it, so describe it there yourself.

The agent that doesn't lead can still read every file its app can reach.

Run `lead give` from the main folder, not from a helper worktree. The agent that doesn't lead can use `cat`, `head`, `tail`, `ls`, `pwd`, `wc`, `grep`, `rg` and `git status`, `log`, `diff` and `show`. Commands with variables, redirects to files or unusual options are blocked, so keep them simple. Open sessions inside the project: shell commands are checked only by the folder they run in.

Codex's sandbox can't write to `.git` and has no network by default. So `lead take codex`, `lead give claude`, `lead usage` and `lead doctor` have to run outside it, which needs approval unless the pre-approvals are installed. Inside it, usage shows as unknown. If Codex's automatic review rejects `lead take codex`, that isn't a refusal by `lead`: the user can approve the command, or run it in their own terminal.

## Switching

**Planned.** The lead finishes its step, stops its background jobs or lists them in `HANDOFF.md`, runs the tests, commits tested work, updates `HANDOFF.md` with the hash of that commit and any deleted files, runs `lead give` and stops. `HANDOFF.md` can stay uncommitted, or get a commit of its own. The user opens the other agent in the same folder and sends the takeover prompt.

**Sudden stop at a limit.** End the old session first, because it may still be running. Don't discard uncommitted changes: they are the half-finished work. `lead take` checks that the old lead is out of usage and records the switch. The new lead marks anything it can't explain as unknown.

**After a limit resets.** The returning agent stays blocked while the other one leads. If the other one has run out too, it can take over with `lead take`.

### Takeover prompt

```text
Take over as the lead on this project. Another agent led it before you.
First run: lead take <claude or codex, whichever you are>
If it is refused, stop and tell me why. Don't edit anything yet.
1. Read AGENTS.md and HANDOFF.md.
2. Run git status, git log -10 and git diff HEAD, and list any open worktrees and
   any jobs that are still running.
3. Check whether the test results in HANDOFF.md are stale. Rerun the quick tests.
   Ask me before any slow or costly test.
4. Tell me: the goal, what is done, what is half done, the decisions that still
   apply, anything that doesn't match HANDOFF.md, and your next step.
Wait for my go-ahead before you edit.
```

## Second opinions

The lead writes `.handoff/brief.md`, then runs one command from the project folder. The helper sees none of the lead's conversation, so the brief must stand alone.

```markdown
# Brief
- Question or task: <one thing>
- Why it matters: <one sentence>
- Files to read: <paths>
- Rules that apply: <constraints>
- Already tried: <what failed, and how>
- Edits: not allowed
- Reply with: answer, evidence (file and line), risks, what you didn't check
```

Claude Code asks Codex:

```bash
codex exec --disable hooks --ignore-rules --sandbox read-only "You are the helper. Read .handoff/brief.md and do what it asks."
```

Codex asks Claude Code:

```bash
claude -p --settings .claude/helper.json --strict-mcp-config --tools "Read,Glob,Grep" --permission-mode dontAsk "You are the helper. Read .handoff/brief.md and do what it asks."
```

Hooks are off for the helper because the lead check would block it. Claude has no shell in this mode, so for a review save the diff first: `git diff HEAD > .handoff/diff.patch`. Don't add `--bare`, which ignores a subscription sign-in. Run long reviews in the background.

## Helper edits

Only for a self-contained task on files the lead won't touch meanwhile. One helper worktree at a time.

1. Commit everything in the main folder. `git status --short` must print nothing.
2. Create the worktree. In the brief, change the edit line to `Edits allowed: <files>`.

    ```bash
    git worktree add ../<project>-helper -b helper/<task>
    mkdir -p ../<project>-helper/.handoff
    cp .handoff/brief.md ../<project>-helper/.handoff/
    ```
3. From inside the worktree, run the helper:

    ```bash
    # Codex as helper
    codex exec --disable hooks --ignore-rules --sandbox workspace-write "You are the helper. Read .handoff/brief.md and do what it asks."
    # Claude Code as helper
    claude -p --settings .claude/helper.json --strict-mcp-config --tools "Read,Glob,Grep,Edit,Write" --permission-mode acceptEdits "You are the helper. Read .handoff/brief.md and do what it asks."
    ```
4. The lead reads the full diff, checks that only the listed files changed, and commits on the helper branch.
5. Test before the merge is final. From the main folder:

    ```bash
    git merge --no-ff --no-commit helper/<task>
    # run the tests, then choose one:
    git commit -m "Merge helper/<task>"   # they passed
    git merge --abort                     # they failed
    ```
6. After a merge, clean up with `git worktree remove ../<project>-helper` and `git branch -d helper/<task>`.

If the change can't be tested, mark it unverified in `HANDOFF.md` and ask the user before merging. A fresh worktree lacks ignored files such as datasets and virtual environments.

The worktree only keeps the changes apart. The helper's permission flags are what restrict it, so don't loosen them.
