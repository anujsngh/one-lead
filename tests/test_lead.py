"""Tests for bin/lead and the templates. Uses fake claude and codex programs, no account."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEAD = os.path.join(REPO, "bin", "lead")
TEMPLATES = os.path.join(REPO, "templates")

FAKE_CODEX = """#!/usr/bin/env python3
import json, sys
for line in sys.stdin:
    msg = json.loads(line)
    if msg.get("id") == 1:
        print(json.dumps({"id": 1, "result": {}}), flush=True)
    if msg.get("id") == 2:
        print(json.dumps({"id": 2, "result": {"rateLimits": {
            "primary": {"usedPercent": %s, "windowDurationMins": 300, "resetsAt": 1798490000},
            "secondary": {"usedPercent": 40, "windowDurationMins": 10080, "resetsAt": 1798900000},
            "rateLimitReachedType": None}}}), flush=True)
"""


def template(name):
    with open(os.path.join(TEMPLATES, name)) as f:
        return f.read()


class LeadTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = os.path.join(self.tmp, "bin")
        self.root = os.path.join(self.tmp, "proj")
        os.mkdir(self.bin)
        self.env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ["PATH"])
        self.make_repo(self.root)
        self.write("AGENTS.md", template("AGENTS.section.md"))
        self.write("HANDOFF.md", "state")
        self.write("a.py", "x")
        self.git("add", "-A")
        self.git("commit", "-qm", "init")
        self.claude(30)
        self.codex(10)

    # helpers

    def git(self, *args, cwd=None):
        subprocess.run(["git", *args], cwd=cwd or self.root, check=True, capture_output=True)

    def make_repo(self, path):
        os.mkdir(path)
        self.git("init", "-q", cwd=path)
        self.git("config", "user.email", "test@example.com", cwd=path)
        self.git("config", "user.name", "Test", cwd=path)
        with open(os.path.join(path, ".gitignore"), "w") as f:
            f.write(".handoff/\n")

    def write(self, name, text):
        time.sleep(0.02)
        with open(os.path.join(self.root, name), "w") as f:
            f.write(text)

    def program(self, name, text):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, 0o755)

    def codex(self, used):
        self.program("codex", FAKE_CODEX % used)

    def handoff(self, text="state"):
        """Save HANDOFF.md the way the lead should: naming the latest commit."""
        head = subprocess.run(["git", "rev-parse", "--short=7", "HEAD"], cwd=self.root, check=True,
                              capture_output=True, text=True).stdout.strip()
        self.write("HANDOFF.md", f"Updated after commit {head}\n{text}")

    def claude(self, session, text=None, code=0):
        text = text or (f"Current session: {session}% used (resets 4:59pm)\n"
                        "Current week (all models): 54% used (resets Jan 26 at 1:59pm)\n"
                        "Current week (Fable): 100% used")
        self.program("claude", f"#!/bin/sh\ncat <<'X'\n{text}\nX\nexit {code}\n")

    def lead(self, *args, cwd=None, stdin=None):
        r = subprocess.run([sys.executable, LEAD, *args], cwd=cwd or self.root, env=self.env, text=True,
                           capture_output=True, input=stdin)
        return r.returncode, r.stdout + r.stderr

    def allowed(self, agent, tool, cwd=None, **tool_input):
        call = {"cwd": cwd or self.root, "tool_name": tool, "tool_input": tool_input}
        code, _ = self.lead("guard", agent, stdin=json.dumps(call))
        self.assertIn(code, (0, 2))
        return code == 0

    def edits(self, agent, cwd=None):
        if agent == "claude":
            return self.allowed(agent, "Edit", cwd, file_path="a.py")
        return self.allowed(agent, "apply_patch", cwd, command="*** Begin Patch")

    def ok(self, *args):
        code, out = self.lead(*args)
        self.assertEqual(code, 0, out)
        return out

    def refused(self, *args, because):
        code, out = self.lead(*args)
        self.assertNotEqual(code, 0, out)
        self.assertIn(because, out)

    # who may edit

    def test_only_the_lead_edits(self):
        self.assertFalse(self.edits("claude"))
        self.ok("take", "claude")
        self.assertTrue(self.edits("claude"))
        self.assertTrue(self.allowed("claude", "Bash", command="python x.py > out"))
        self.assertFalse(self.edits("codex"))

    def test_blocked_agent_may_only_read(self):
        self.ok("take", "claude")
        for command in ("git status && git diff HEAD", "cat a.py | head -5", "rg foo", "lead take codex"):
            self.assertTrue(self.allowed("codex", "Bash", command=command), command)
        for command in ("echo a > a.py", "cat a.py; rm a.py", "git commit -m x", "git diff --output=a.py",
                        "cat $(rm a.py)", "cat x & rm y", "lead status && rm a", "git\npush"):
            self.assertFalse(self.allowed("codex", "Bash", command=command), command)

    def test_git_read_options_cannot_hide_output(self):
        self.ok("take", "claude")
        for command in ('git diff --out"put"=proof.txt', r"git diff --out\put=proof.txt",
                        "git diff --out${suffix}=proof.txt", "git log --output=proof.txt"):
            self.assertFalse(self.allowed("codex", "Bash", command=command), command)
        for command in ("git log -10", "git status --short", "git diff --stat HEAD"):
            self.assertTrue(self.allowed("codex", "Bash", command=command), command)

    def test_ordinary_reads_are_allowed(self):
        self.ok("take", "claude")
        for command in ('grep "def main" a.py', "rg 'foo|bar$' src", r'grep "a\|b" a.py', "ls *.py", "cat ~/x",
                        "rg -g '*.py' foo", "git diff HEAD~1", "git log --graph --format='%h %s'",
                        "git --no-pager log -n 5", "git show HEAD:a.py 2>/dev/null | head -5",
                        "git status 2>&1", "git log -- 'src/*.py'"):
            self.assertTrue(self.allowed("codex", "Bash", command=command), command)

    def test_reads_cannot_start_programs_or_hide_options(self):
        self.ok("take", "claude")
        for command in ("rg --hostname-bin ./x foo", "rg --pre=./x foo", 'rg --p"re" ./x foo', "rg foo *",
                        "git diff *", "git diff ''*", "git diff --ext-diff", "git diff {--output=x,y}",
                        'cat "$(rm a.py)"', "cat 'a' > b", "cat a 2>b", "cat a 2>&1b", "cat 'a", "X=1 git diff",
                        "cd .. && ls", "git -c x.y=z diff"):
            self.assertFalse(self.allowed("codex", "Bash", command=command), command)

    def test_only_the_lead_can_give_and_non_lead_cannot_claim(self):
        self.ok("take", "claude")
        self.handoff()
        for command in ("lead give codex done", "lead claim codex", "lead take claude",
                        "lead status && lead claim codex", "lead take codex extra"):
            self.assertFalse(self.allowed("codex", "Bash", command=command), command)
        for command in ("lead status", "lead usage", "lead take codex"):
            self.assertTrue(self.allowed("codex", "Bash", command=command), command)
        self.assertTrue(self.allowed("claude", "Bash", command="lead give codex done"))
        self.ok("give", "codex", "done")
        self.assertFalse(self.allowed("claude", "Bash", command="lead claim claude"))
        self.ok("take", "codex")
        self.assertFalse(self.allowed("claude", "Bash", command="lead give claude done"))

    def test_record_is_protected(self):
        self.ok("take", "claude")
        record = ".git/one-lead-record/lead.log"
        self.assertTrue(os.path.exists(os.path.join(self.root, record)))
        self.assertFalse(self.allowed("claude", "Bash", command=f"echo x >> {record}"))
        self.assertFalse(self.allowed("claude", "Bash", command="mv .git/one-lead-record /tmp"))
        self.assertFalse(self.allowed("claude", "Write", file_path=record))
        self.assertFalse(self.allowed("claude", "Write", cwd=self.tmp, file_path=f"proj/{record}"))
        self.assertTrue(self.allowed("claude", "Bash", command=f"cat {record}"))

    def test_record_survives_git_clean(self):
        self.ok("take", "claude")
        self.git("clean", "-fdxq")
        self.assertIn("Lead: claude", self.ok("status"))
        self.assertFalse(self.edits("codex"))

    def test_record_that_cannot_be_written_is_explained(self):
        with open(os.path.join(self.root, ".git", "one-lead-record"), "w"):
            pass
        self.refused("take", "claude", because="Can't write the switch record")

    def test_edits_from_outside_the_project_are_checked(self):
        self.ok("take", "claude")
        plain = os.path.join(self.tmp, "plain")
        self.make_repo(plain)
        link = os.path.join(self.tmp, "link.py")
        os.symlink(os.path.join(self.root, "a.py"), link)
        for cwd in (self.tmp, plain):
            new = os.path.join(self.root, "new", "dir", "b.py")
            for path in (os.path.join(self.root, "a.py"), new, os.path.relpath(new, cwd), link):
                self.assertFalse(self.allowed("codex", "Edit", cwd, file_path=path), path)
                self.assertTrue(self.allowed("claude", "Edit", cwd, file_path=path), path)
            self.assertFalse(self.allowed("codex", "NotebookEdit", cwd, notebook_path=f"{self.root}/n.ipynb"))
            for line in ("Add File: {}/n.py", "Update File: {}/a.py", "Delete File: {}/a.py",
                         "Update File: ok.py\n*** Move to: {}/b.py"):
                patch = "*** Begin Patch\n*** " + line.format(self.root) + "\n*** End Patch"
                self.assertFalse(self.allowed("codex", "apply_patch", cwd, command=patch), patch)
            self.assertTrue(self.allowed("codex", "Edit", cwd, file_path="ok.py"))

    def test_working_inside_the_git_folder_is_checked(self):
        self.ok("take", "claude")
        self.assertFalse(self.edits("codex", cwd=os.path.join(self.root, ".git")))

    def test_block_applies_only_to_projects_that_opted_in(self):
        plain = os.path.join(self.tmp, "plain")
        self.make_repo(plain)
        with open(os.path.join(plain, "HANDOFF.md"), "w") as f:
            f.write("used for something else")
        self.assertTrue(self.edits("codex", cwd=plain))
        self.assertTrue(self.edits("codex", cwd=self.tmp))

    def test_worktree_and_subfolder_use_the_main_record(self):
        self.ok("take", "claude")
        tree = os.path.join(self.tmp, "tree")
        self.git("worktree", "add", "-q", tree, "-b", "helper/x")
        sub = os.path.join(self.root, "sub")
        os.mkdir(sub)
        for cwd in (tree, sub):
            self.assertIn("Lead: claude", self.lead("status", cwd=cwd)[1])
            self.assertFalse(self.edits("codex", cwd=cwd))

    def nested(self):
        """A git-ignored repository inside the project, with a worktree outside it."""
        inner, tree = os.path.join(self.root, "libs", "inner"), os.path.join(self.tmp, "inner-tree")
        os.mkdir(os.path.join(self.root, "libs"))
        self.write(".gitignore", ".handoff/\nlibs/\n")
        self.git("commit", "-qam", "ignore")
        self.make_repo(inner)
        self.git("add", "-A", cwd=inner)
        self.git("commit", "-qm", "init", cwd=inner)
        self.git("worktree", "add", "-q", tree, "-b", "x", cwd=inner)
        return inner, tree

    def test_nested_repositories_belong_to_the_project_around_them(self):
        self.ok("take", "claude")
        for cwd in self.nested():
            self.assertFalse(self.edits("codex", cwd=cwd), cwd)
            self.assertFalse(self.allowed("codex", "Bash", cwd, command="echo x > f"), cwd)
            self.assertFalse(self.allowed("codex", "Edit", self.tmp, file_path=f"{cwd}/new/f"), cwd)
            self.assertTrue(self.edits("claude", cwd=cwd), cwd)
            # It can't make itself the lead of just the nested repository either.
            code, out = self.lead("take", "codex", cwd=cwd)
            self.assertNotEqual(code, 0, out)
            self.assertIn(f"Project: {self.root}\nLead: claude", self.lead("status", cwd=cwd)[1])

    def test_nested_repository_can_have_its_own_lead(self):
        self.ok("take", "claude")
        inner, tree = self.nested()
        with open(os.path.join(inner, "AGENTS.md"), "w") as f:
            f.write(template("AGENTS.section.md"))
        self.assertEqual(self.lead("take", "codex", cwd=inner)[0], 0)
        for cwd in (inner, tree):
            self.assertTrue(self.edits("codex", cwd=cwd))
            self.assertFalse(self.edits("claude", cwd=cwd))
        self.assertFalse(self.edits("codex"))

    def test_switches_list_uncommitted_work_elsewhere(self):
        self.ok("take", "claude")
        inner, tree = self.nested()
        self.handoff()
        self.assertNotIn("elsewhere", self.ok("give", "codex", "x"))
        with open(os.path.join(tree, "new.py"), "w") as f:
            f.write("x")
        out = self.ok("take", "codex")
        self.assertIn(f"wasn't checked for: {tree}\n", out)
        self.assertIn("jobs that claude left running", out)
        with open(os.path.join(inner, "new.py"), "w") as f:
            f.write("x")
        self.handoff()
        self.assertIn(f"wasn't checked for: {', '.join(sorted((tree, inner)))}\n",
                      self.ok("give", "claude", "x"))

    def test_record_does_not_depend_on_the_time_zone(self):
        self.env["TZ"] = "Asia/Kolkata"
        self.ok("take", "claude")
        self.handoff()
        self.env["TZ"] = "America/New_York"  # an earlier local time than the takeover
        self.ok("give", "codex", "x")
        self.ok("take", "codex")
        self.env["TZ"] = "Asia/Tokyo"
        self.refused("give", "claude", "x", because="older")

    # switching

    def test_take_is_refused_while_the_lead_has_usage(self):
        self.ok("take", "claude")
        self.refused("take", "codex", because="still has usage")

    def test_take_is_refused_when_usage_is_unknown(self):
        self.ok("take", "claude")
        self.claude(0, text="something new")
        self.refused("take", "codex", because="unknown")
        os.remove(os.path.join(self.bin, "claude"))
        self.env["PATH"] = self.bin + os.pathsep + "/usr/bin:/bin"
        self.refused("take", "codex", because="unknown")

    def test_takeover_at_a_limit_and_back(self):
        self.ok("take", "claude")
        self.claude(100)
        self.assertIn("resets 4:59pm", self.ok("take", "codex"))
        self.claude(0)
        self.assertFalse(self.edits("claude"))
        self.refused("take", "claude", because="still has usage")
        self.codex(100)
        self.ok("take", "claude")
        self.assertTrue(self.edits("claude"))
        self.assertFalse(self.edits("codex"))

    def test_handover(self):
        self.handoff("saved just before the takeover")
        time.sleep(0.02)
        self.ok("take", "claude")
        self.refused("give", "codex", "limit near", because="older")
        self.handoff("new state")
        self.write("a b.py", "written after the handoff")
        self.refused("give", "codex", "limit near", because="older")
        self.handoff("newest state")
        self.codex(100)
        self.refused("give", "codex", "limit near", because="out of usage")
        self.codex(10)
        self.ok("give", "codex", "limit near | done")
        self.assertFalse(self.edits("claude"))
        self.assertFalse(self.edits("codex"))
        self.ok("take", "codex")
        self.assertTrue(self.edits("codex"))

    def test_handover_that_was_never_picked_up(self):
        self.ok("take", "claude")
        self.handoff()
        self.ok("give", "codex", "limit near")
        self.ok("take", "claude")
        self.assertTrue(self.edits("claude"))

    def test_user_can_claim_and_only_the_lead_can_give(self):
        self.ok("take", "claude")
        self.refused("give", "claude", "x", because="codex isn't the lead")
        self.ok("claim", "codex")
        self.assertTrue(self.edits("codex"))

    def test_handover_needs_the_latest_commit(self):
        self.ok("take", "claude")
        self.handoff()
        self.write("a.py", "y")
        self.git("commit", "-qam", "work")
        self.refused("give", "codex", "x", because="latest commit")
        self.handoff()
        self.git("add", "HANDOFF.md")
        self.git("commit", "-qm", "only the handoff")
        self.ok("give", "codex", "x")

    def test_handover_needs_deleted_files_named(self):
        os.mkdir(os.path.join(self.root, "old"))
        for name in ("old/b.py", "old/c.py"):
            self.write(name, "x")
        self.git("add", "-A")
        self.git("commit", "-qm", "more")
        self.ok("take", "claude")
        self.handoff("see data.py and old/ideas.md")
        os.remove(os.path.join(self.root, "a.py"))
        shutil.rmtree(os.path.join(self.root, "old"))
        self.refused("give", "codex", "x", because="a.py, old/b.py, old/c.py")
        self.handoff("deleted a.py and old/.")
        self.ok("give", "codex", "x")

    def test_handover_only_from_the_main_folder(self):
        self.ok("take", "claude")
        self.handoff()
        tree = os.path.join(self.tmp, "tree")
        self.git("worktree", "add", "-q", tree, "-b", "helper/x")
        code, out = self.lead("give", "codex", "x", cwd=tree)
        self.assertNotEqual(code, 0)
        self.assertIn("main folder", out)
        sub = os.path.join(self.root, "sub")
        os.mkdir(sub)
        self.assertEqual(self.lead("give", "codex", "x", cwd=sub)[0], 0)

    # failed checks

    def test_handover_is_refused_when_git_status_fails(self):
        self.ok("take", "claude")
        self.handoff()
        self.program("git", f"""#!/bin/sh
[ "$1" = status ] && exit 1
exec {shutil.which("git")} "$@"
""")
        self.refused("give", "codex", "x", because="git status failed")

    def test_failed_claude_check_is_unknown(self):
        self.ok("take", "claude")
        self.claude(100, code=1)
        self.refused("take", "codex", because="unknown")

    def test_reads_the_usage_text_of_claude_code_2_1_358(self):
        self.claude(0, text="""You are currently using your subscription to power your Claude Code usage

Current session: 1% used · 27m of 5h · resets Dec 29, 6:30am (Asia/Kolkata)
Current week (all models): 76% used · day 2 of 7 · resets Jan 3, 2027, 2:30pm (Asia/Kolkata)
Current week (Fable): 100% used · resets Jan 3, 2027, 2:30pm (Asia/Kolkata)

Last 24h · 33 requests · 1 session
  60%  Start fresh when you switch tasks · run /clear""")
        out = self.ok("usage")
        self.assertIn("claude: Current session 1% used, resets Dec 29, 6:30am (Asia/Kolkata)\n", out)
        self.assertIn("claude: Current week 76% used, resets Jan 3, 2027, 2:30pm (Asia/Kolkata)\n", out)
        self.assertNotIn("100%", out)
        self.claude(30)
        self.assertIn("claude: Current session 30% used, resets 4:59pm\n", self.ok("usage"))

    def test_missing_claude_login_is_explained(self):
        costs = "Estimated cost: $0.0000"
        for signed_in, because in (("false", "isn't signed in"), ("true", "sign-in expired")):
            self.program("claude", f"""#!/bin/sh
[ "$1" = auth ] && echo '{{"loggedIn": {signed_in}}}' || echo '{costs}'
""")
            self.assertIn(because, self.ok("usage"))

    def test_claude_usage_is_the_plans_even_with_an_api_key_set(self):
        self.program("claude", """#!/bin/sh
if [ -n "$ANTHROPIC_API_KEY$ANTHROPIC_AUTH_TOKEN$ANTHROPIC_BASE_URL" ]; then
    echo "Estimated cost: 0.0000"
else
    echo "Current session: 30% used"
fi
""")
        for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL"):
            self.env[name] = "x"
            self.assertIn("claude: Current session 30% used", self.ok("usage"), name)
            del self.env[name]

    def test_malformed_codex_usage_is_unknown(self):
        self.ok("take", "codex")
        for used in ("None", '"100"', "True", "[]", "-1"):
            self.codex(used)
            self.refused("take", "claude", because="unknown")
            self.assertIn("codex: unknown", self.ok("usage"))

    def test_old_records_without_fractions_still_work(self):
        self.ok("take", "claude")
        with open(os.path.join(self.root, ".git", "one-lead-record", "lead.log"), "w") as f:
            f.write("2026-01-15 14:05:12 | claude | took over | first lead\n")
        self.handoff()
        self.ok("give", "codex", "x")

    # doctor

    def install(self):
        """A complete setup in its own home folder."""
        home = os.path.join(self.tmp, "home")
        for name in (".local/bin", ".claude", ".codex"):
            os.makedirs(os.path.join(home, name))
        self.env.update(HOME=home, PATH=os.path.join(home, ".local", "bin") + os.pathsep + self.env["PATH"])
        for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "ANTHROPIC_API_KEY"):
            self.env.pop(name, None)
        shutil.copy(LEAD, os.path.join(home, ".local", "bin", "lead"))
        shutil.copy(os.path.join(TEMPLATES, "claude-user-hook.json"), os.path.join(home, ".claude", "settings.json"))
        hooks = os.path.join(home, ".codex", "hooks.json")
        shutil.copy(os.path.join(TEMPLATES, "codex-user-hook.json"), hooks)
        with open(os.path.join(home, ".codex", "config.toml"), "w") as f:
            f.write(f'[a]\nb = 1\n\n[hooks.state."{hooks}:pre_tool_use:0:0"]\ntrusted_hash = "sha256:1"\n\n[c]\n')
        return home

    def change(self, path, old, new):
        with open(path) as f:
            text = f.read()
        self.assertIn(old, text)
        with open(path, "w") as f:
            f.write(text.replace(old, new))

    def fixes(self, cwd=None):
        code, out = self.lead("doctor", cwd=cwd)
        found = re.findall(r"^  FIX +(.*)$", out, re.M)
        self.assertEqual(code, 1 if found else 0, out)
        return found

    def test_doctor_accepts_a_complete_setup(self):
        self.install()
        for step in ((), ("take", "claude"), ("give", "codex", "x"), ("take", "codex")):
            if step[:1] == ("give",):
                self.handoff()
            if step:
                self.ok(*step)
            self.assertEqual(self.fixes(), [])
        self.assertIn("claude: the hook runs, and blocks edits", self.ok("doctor"))
        self.assertIn("codex: the hook runs, and allows edits", self.ok("doctor"))
        self.assertIn("nothing is blocked here", self.lead("doctor", cwd=self.tmp)[1])
        self.assertTrue(self.allowed("claude", "Bash", command="lead doctor"))

    def test_doctor_changes_nothing(self):
        self.install()
        self.ok("doctor")
        self.assertFalse(os.path.exists(os.path.join(self.root, ".git", "one-lead-record")))
        self.assertEqual(sorted(os.listdir(self.root)), [".git", ".gitignore", "AGENTS.md", "HANDOFF.md", "a.py"])

    def test_doctor_finds_hook_problems(self):
        claude, codex = ".claude/settings.json", ".codex/hooks.json"
        for path, old, new, because in (
                (claude, "guard claude", "guard nobody", "no lead hook"),
                (claude, "Edit|Write|", "Write|", "doesn't name Edit"),
                (claude, " || exit 2", "", "doesn't end in || exit 2"),
                (claude, '{\n  "hooks"', '{\n  "disableAllHooks": true,\n  "hooks"', "disableAllHooks is on"),
                (claude, "{", "", "can't read the hooks"),
                (claude, '"\\"$HOME', '"true || \\"$HOME', "should block edits here"),
                (codex, "Bash|apply_patch", "Bash", "doesn't name apply_patch"),
                (".codex/config.toml", "trusted_hash", "other", "isn't approved"),
                (".codex/config.toml", "trusted_hash", "enabled = false\ntrusted_hash", "turned off")):
            home = self.install()
            self.change(os.path.join(home, path), old, new)
            self.assertIn(because, "\n".join(self.fixes()), (path, new))
            shutil.rmtree(home)

    def test_doctor_finds_script_usage_and_project_problems(self):
        home = self.install()
        self.change(os.path.join(home, ".local", "bin", "lead"), "import datetime", "# edited\nimport datetime")
        self.assertIn("was changed", "\n".join(self.fixes()))
        self.change(os.path.join(home, ".local", "bin", "lead"), 'VERSION = "', 'VERSION = "9.')
        self.claude(0, text="Estimated cost: $0.0000")
        self.write("CLAUDE.md", "rules")
        os.remove(os.path.join(self.root, "HANDOFF.md"))
        found = "\n".join(self.fixes())
        for because in ("is version 9.", "claude: usage is unknown", "doesn't import AGENTS.md", "HANDOFF.md is missing"):
            self.assertIn(because, found)
        os.remove(os.path.join(home, ".local", "bin", "lead"))
        self.assertIn("is missing or can't be run", "\n".join(self.fixes()))

    # the templates agree with each other

    def test_helper_commands_match_everywhere(self):
        doc = template("one-lead.md")
        commands = re.findall(r"^(?:codex exec|claude -p) .*$", doc, re.M)
        self.assertEqual(len(commands), 2)
        codex, claude = commands
        allow = json.loads(template("claude-project-settings.json"))["permissions"]["allow"]
        self.assertIn(f"Bash({codex})", allow)
        pattern = re.search(r'pattern = (\["claude".*\])', template("codex.rules")).group(1)
        quoted = [w.strip('"') for w in re.findall(r'"[^"]*"|\S+', claude)]
        self.assertEqual(json.loads(pattern), quoted)

    def test_templates_are_valid(self):
        for name in os.listdir(TEMPLATES):
            if name.endswith(".json"):
                json.loads(template(name))
        section = template("AGENTS.section.md")
        version = self.ok("version").strip()
        self.assertTrue(section.startswith(f"<!-- one-lead:begin v{version} -->"))
        self.assertTrue(section.rstrip().endswith("<!-- one-lead:end -->"))


if __name__ == "__main__":
    unittest.main()
