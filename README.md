# One Lead

[![Tests](https://github.com/anujsngh/one-lead/actions/workflows/tests.yml/badge.svg)](https://github.com/anujsngh/one-lead/actions/workflows/tests.yml)

**Let Claude Code and Codex take turns leading the same project, without losing context or editing over each other.**

When one agent reaches its usage limit, the other continues from where it stopped. When the limit resets, the first one can't quietly resume and overwrite the new work.

> **Status: early version.** The script is tested, but see [what is and isn't tested](#what-is-tested) before you rely on it.

## Set it up

Open Claude Code or Codex in your project and send this:

```text
Clone https://github.com/anujsngh/one-lead at its latest release tag into a
temporary folder. Read its SETUP.md and set it up in this project. Adapt it to
what is already here, and show me your plan before you change anything.
```

The agent looks at your project, proposes what to add, and merges it with your existing setup. Use the same prompt for every project. The machine-wide part is only done once.

**Read the files first.** Setup adds a script and two hooks to your machine, and the hooks run before the agents' edits and commands. Treat that like installing any other program.

You need macOS, Linux or WSL, Git, Python 3.8 or later, and both command-line tools signed in to your own accounts.

## How it works

- **One agent leads, and only the lead edits.** A hook in each app checks a small record before every edit and command. The other agent can still read.
- **Context lives in the repo.** `AGENTS.md` holds the rules, and `HANDOFF.md` holds the goal, state, decisions and next step. The lead updates it as it works, so a sudden stop loses little.
- **Switches are explicit.** The lead hands over with a reason. The other agent can take over without a handover only if the lead is out of usage, or you say so.
- **Limits are used up before switching.** Both agents can check both plans' usage without a model call.
- **Second opinions are optional.** The lead can ask the other agent a read-only question, or let it edit in a separate Git worktree.

```text
2026-01-15 14:05:12 | claude | took over | first lead
2026-01-15 17:48:30 | claude | handed over | to codex: 96% of the 5-hour window used
2026-01-15 17:50:02 | codex | took over | handed over by claude
```

| Command | What it does |
| --- | --- |
| `lead status` | Shows who leads and the last five switches |
| `lead usage` | Shows how much of both plans is used |
| `lead doctor` | Checks the script, both hooks, the sign-ins and this project, and says what to fix |
| `lead give codex "reason"` | Hands the lead to Codex. Refused if `HANDOFF.md` looks out of date |
| `lead take codex` | Codex takes over, if that is allowed |
| `lead claim codex` | You run this in your own terminal to make Codex the lead |

There is no server, no extra model and no proxy. Both agents run in their official apps on your own accounts.

## What is tested

- **Tested:** the script's rules for switching and blocking, with simulated usage figures, on Linux and macOS with Python 3.8 and 3.14.
- **Tested:** Claude Code 2.1.358 and Codex 0.180.0-alpha.5.1 were each blocked by the hook when they weren't the lead.
- **Tested:** a full round trip from Claude to Codex and back, in both desktop apps on Linux.
- **Tested:** real usage figures from signed-in accounts for both agents.
- **Tested:** the setup prompt, run in Claude Code on Linux in a project with its own rules and settings. The script and hooks were already installed.
- **Not yet confirmed:** taking over at a real usage limit, the optional pre-approvals and second opinions in live sessions, both apps on macOS, and anything on WSL.

Setup ends with a short test of the block in both apps. Don't skip it.

## Limits

- **The block is a guardrail, not a security boundary.** It covers shell commands and file edits. An agent with other tools, such as MCP servers, could still change files.
- **Not leading doesn't mean not seeing.** The other agent can still read every file its app can reach, including ignored ones such as `.env`. Don't rely on One Lead to keep private data from either agent.
- **Running jobs survive a switch.** The block checks a command when it starts. A background job of the old lead can keep changing files, so check for those after a takeover.
- **Nested repositories follow the project around them,** unless they have their own One Lead section. A switch lists uncommitted work in them and in other worktrees, up to three folders deep, but doesn't check that `HANDOFF.md` covers it.
- **Open sessions inside the project.** File edits are checked wherever a session starts, but shell commands are checked only by the folder they run in.
- **The handover check can't judge content.** It checks that `HANDOFF.md` is newer than the changed files and names the latest commit and any deleted files. It can't tell whether the text is right.
- **Some context is always lost.** Hidden reasoning and open tool state don't transfer.
- **You start the other agent yourself.** Neither app can open a session in the other.
- **One record per working copy.** It doesn't coordinate several people or machines.
- **It depends on the apps' behaviour.** Claude's usage is read from text output. If the format changes, usage shows as unknown and taking over needs your approval.
- **Use it within your plans' terms.** It doesn't pool accounts, share logins or get around limits.

## Similar projects

Many tools pass context between coding agents, for example by converting sessions or running both agents in one interface. One Lead is for people who want to stay in the official apps and need a firm rule about who may edit. If you mainly want your chat history moved across, another tool will suit you better.

## What's in this repo

| Path | Purpose |
| --- | --- |
| [`SETUP.md`](SETUP.md) | Instructions for the agent that does the setup, including updating and removing |
| [`bin/lead`](bin/lead) | The script: record, usage checks and block |
| [`templates/`](templates) | Files the agent adapts to your project |
| [`tests/`](tests) | Run with `python3 -m unittest discover -s tests` |

## License

[MIT](LICENSE). This is an independent project, not affiliated with or endorsed by Anthropic or OpenAI. Claude Code and Codex are their products.
