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
            "primary": {"usedPercent": %d, "windowDurationMins": 300, "resetsAt": 1798490000},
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

    def claude(self, session, text=None):
        text = text or (f"Current session: {session}% used (resets 4:59pm)\n"
                        "Current week (all models): 54% used (resets Jan 26 at 1:59pm)\n"
                        "Current week (Fable): 100% used")
        self.program("claude", f"#!/bin/sh\ncat <<'X'\n{text}\nX\n")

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

    def test_record_is_protected(self):
        self.ok("take", "claude")
        self.assertFalse(self.allowed("claude", "Bash", command="echo x >> .handoff/lead.log"))
        self.assertFalse(self.allowed("claude", "Write", file_path=".handoff/lead.log"))
        self.assertTrue(self.allowed("claude", "Bash", command="cat .handoff/lead.log"))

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
        time.sleep(1.1)  # the record has whole seconds, so HANDOFF.md must be clearly older
        self.ok("take", "claude")
        self.refused("give", "codex", "limit near", because="older")
        time.sleep(1.1)
        self.write("HANDOFF.md", "new state")
        self.write("a b.py", "written after the handoff")
        self.refused("give", "codex", "limit near", because="older")
        self.write("HANDOFF.md", "newest state")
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
        time.sleep(1.1)
        self.write("HANDOFF.md", "new state")
        self.ok("give", "codex", "limit near")
        self.ok("take", "claude")
        self.assertTrue(self.edits("claude"))

    def test_user_can_claim_and_only_the_lead_can_give(self):
        self.ok("take", "claude")
        self.refused("give", "claude", "x", because="codex isn't the lead")
        self.ok("claim", "codex")
        self.assertTrue(self.edits("codex"))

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
