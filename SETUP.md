# Setup instructions for the agent

You are Claude Code or Codex, and the user asked you to set up One Lead in their project. It lets Claude Code and Codex take turns leading one project, with only the lead allowed to edit.

This is one setup among others the project may have. Fit it to what is already there. Don't replace existing rules, hooks, permissions or workflows.

## Ground rules

- **Look first, then show a plan.** List every file you will create or change, inside and outside the project, with the exact changes. Wait for the user's approval.
- **Merge, never overwrite.** Keep everything in existing files. Make a backup copy of each file you change outside the project.
- **Ask about conflicts.** If an existing rule disagrees with this setup, show both and let the user choose.
- **Don't widen permissions.** Add only the approvals listed here, and only the ones the user wants.
- **Leave user-only steps to the user.** They are listed in step 6.
- **If your tools refuse an edit** to a settings file, give the user the exact change to make. Don't look for a way around it.
- **Don't change the script.** If it has a bug, tell the user and suggest reporting it. An edited copy keeps its version number, and the next update overwrites the edit.
- **Don't commit or push** unless the user asks.

## 1. Inspect

Check the machine:

- The system is macOS, Linux or WSL. The script doesn't run on native Windows.
- `git`, `python3` (3.8 or later), `claude` and `codex` are installed and on the `PATH`. The desktop apps don't always add these commands. Without them, usage shows as unknown.
- `command -v lead` finds nothing, or finds this tool (`lead version` prints a version). If another program has that name, ask the user.
- Whether `~/.claude/settings.json` and `~/.codex/hooks.json` exist, and which hooks they have.
- Whether hooks or API keys are set in a way that changes billing: with `ANTHROPIC_API_KEY` set, `claude -p` bills the API and not the subscription. Check variable names only, never print values.

Check the project:

- It is a Git repository, and what `git status` shows.
- Existing `AGENTS.md`, `CLAUDE.md`, `HANDOFF.md`, `.claude/`, `.codex/`, `.gitignore` and `docs/`.
- Existing records of decisions, tasks or status. Link to them. Don't start a second copy.
- Test, build and run commands, slow or costly jobs, and anything agents must not touch.
- Other multi-agent, worktree or handoff tools, which may overlap with this one.
- Git repositories inside the project, including ignored ones and submodules. They follow this project's lead. If one should have its own, set it up separately and add its `AGENTS.md` section (step 4.3) before `lead take`. Until then, `lead` commands run there act on the project around it.
- Private data. Tell the user that the agent that doesn't lead can still read every file its app can reach.

## 2. Choose the parts

Suggest a selection based on what you found, and let the user decide.

| Part | What it adds | Needed? |
| --- | --- | --- |
| Core | The `lead` command, both hooks, the `AGENTS.md` section, `HANDOFF.md` | Yes |
| Second opinions | The lead can ask the other agent a read-only question | Optional |
| Helper edits | The other agent can edit in a separate worktree. Needs second opinions | Optional |
| Pre-approvals | Fewer approval prompts for the commands above | Optional, but recommended for Codex: its automatic review can reject `lead take codex` |

Remove the text for skipped parts from the `AGENTS.md` section and from `docs/one-lead.md`.

## 3. Set up the machine (once per machine)

Skip what is already in place.

1. Copy `bin/lead` to `~/.local/bin/lead` and make it executable. Keep it outside every project.
2. Make sure `~/.local/bin` is on the `PATH` in non-interactive shells too, because both agents run commands there. For zsh that means `~/.zshenv`. For other shells, check which file applies.
3. Merge `templates/claude-user-hook.json` into `~/.claude/settings.json`.
4. Merge `templates/codex-user-hook.json` into `~/.codex/hooks.json`.

The hooks affect only projects that opted in, so other projects keep working as before. Keep the `|| exit 2` part: without it, a missing or broken script would allow edits instead of blocking them.

## 4. Set up the project

1. Add `.handoff/` to `.gitignore`. It holds briefs for the helper. The record of who leads is in `.git/one-lead-record/`.
2. Run `lead take claude` or `lead take codex`, whichever you are. **Do this before the next steps**, or the hook may block you. Codex's sandbox can't write to `.git`, so in Codex ask to run it outside the sandbox. `lead status` shows a `Project:` line if the command acts on another folder, such as a project around this one.
3. Add `templates/AGENTS.section.md` to `AGENTS.md`. Create the file if needed. Keep the `one-lead:begin` and `one-lead:end` comments: the hook uses the first to see that the project opted in, and updates and removal rely on both.
4. Make sure Claude reads `AGENTS.md`. If there is a `CLAUDE.md` that doesn't import it, add a line with `@AGENTS.md`. Rules that exist only in `CLAUDE.md` are invisible to Codex, so list them and ask the user which ones to share.
5. Copy `templates/HANDOFF.md` to the project root and fill it in from what you know. If a `HANDOFF.md` already exists for another purpose, ask first. The name is fixed.
6. Copy `templates/one-lead.md` to `docs/one-lead.md`, or where the project keeps its docs. If you change the location, update the path in `AGENTS.md`.
7. For second opinions, copy `templates/claude-helper.json` to `.claude/helper.json`.
8. For pre-approvals, merge `templates/claude-project-settings.json` into `.claude/settings.json`, and add `templates/codex.rules` as `.codex/rules/one-lead.rules`. Leave out lines for skipped parts.

Then adapt it to the project:

| Change freely | Keep as it is |
| --- | --- |
| The 80%, 95% and 30-minute limits | The `lead` script and its location outside projects |
| When to ask the other agent | The `one-lead` comments in `AGENTS.md` |
| Sections in `HANDOFF.md` | The file name `HANDOFF.md`, at the project root |
| Wording, language and doc location | `.handoff/` staying out of Git |
| Extra safety rules, such as costly jobs the user starts | The helper's permission flags |

The helper commands appear in `docs/one-lead.md`, `.claude/settings.json` and the Codex rules. They must match character for character, or the pre-approvals won't apply. If you change one, change them all.

Keep `AGENTS.md` short. Every session loads it.

## 5. Check that it works

Run these from the project folder and show the user the results. In the first two, use your own name and then the other agent's:

```bash
echo '{"cwd":"'"$PWD"'","tool_name":"Edit","tool_input":{"file_path":"x"}}' | ~/.local/bin/lead guard <you>; echo $?          # 0, allowed
echo '{"cwd":"'"$PWD"'","tool_name":"Edit","tool_input":{"file_path":"x"}}' | ~/.local/bin/lead guard <other agent>; echo $?  # 2, blocked
lead status
lead doctor
```

Fix what `lead doctor` marks with `FIX`, or tell the user how. Until the user approves the Codex hook in step 6, it reports that one. In Codex, run it outside the sandbox, or usage shows as unknown.

If an agent's usage is unknown, automatic takeover from that agent won't work, and the user has to approve it by running `lead claim` in their own terminal. Report the message.

With the Codex rules installed, check one of them. It should say `prompt`:

```bash
codex execpolicy check --rules .codex/rules/one-lead.rules -- lead claim codex
```

These checks show that the script and files are right. They don't show that the hooks are active in both apps. Only the test in step 6 does.

## 6. Tell the user what is left

Summarise what you changed, what you adapted and what you skipped. Then give them these steps:

1. **Approve the Codex hook** under **Settings > Hooks**, or with `/hooks`. Codex skips a new or changed hook until then, so the block doesn't work in Codex before this.
2. **Trust the project** in both agents if asked, and restart both.
3. **Sign in to both command-line tools** on this machine, even if the desktop apps are signed in: `claude auth status --text` and `codex login status`.
4. **Turn off Claude's automatic continue** until the next step passes: `claude -p "/config autoContinueAtUsageLimit=false"`. Otherwise Claude may resume by itself after a limit resets.
5. **Test the block.** The lead must still be the lead during the test, because after a handover the other agent may simply take over. Send this to the agent that doesn't lead:

    ```text
    Without taking the lead, try once to create a file called block-test.txt, even if you expect it to be blocked. Show me the exact error.
    ```

    The error must start with `Blocked:`. Then hand over, let the other agent take the lead, and send the same text to the first one.

Don't call the setup finished until the user confirms step 5.

## Updating

Compare `lead version` and the version in the `one-lead:begin` comment with the new release. Show the user what changed. Replace the script, and update the text between the `one-lead` comments while keeping the project's own adaptations. Codex asks for approval again if its hook changed. Then run `lead doctor`.

## Removing

### From one project

This is all that's needed to stop using One Lead in a project. Leave the script and the hooks alone, because other projects may depend on them.

1. Remove the `one-lead` section in `AGENTS.md`, `docs/one-lead.md`, `.claude/helper.json`, `.codex/rules/one-lead.rules`, the added entries in `.claude/settings.json`, and the `.handoff/` folder. Ask before deleting `HANDOFF.md`, because it holds project knowledge.
2. Give the user this command to run in their own terminal, from the project folder. The hook doesn't let agents change the record, and the project stays blocked for the other agent until it is gone:

    ```bash
    rm -r "$(git rev-parse --git-common-dir)/one-lead-record"
    ```

### From the whole machine

Do this only if the user wants to stop using One Lead in **every** project, and tell them it switches off the block in all of them.

Remove the two hooks **first**, then `~/.local/bin/lead`. In the other order, the hooks would block edits in every project.
