import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "template" / ".agents" / "ideias" / "guard.py"
sys.path.insert(0, str(GUARD.parent))
import guard  # noqa: E402


def bash(command):
    return {"tool_name": "Bash", "tool_input": {"command": command}}


def read(path):
    return {"tool_name": "Read", "tool_input": {"file_path": path}}


class PreToolTest(unittest.TestCase):
    def test_blocks_secret_reads(self):
        for event in (bash("cat .env"), bash("type config\\.env.local"), bash("grep KEY .env.production"),
                      bash("cat .env.production.local"), bash("grep SECRET .env.development.local"),
                      bash('cat ".env.production.local"'), bash("FOO=1 cat .env.local"),
                      read("C:\\proj\\.env.local"), read("/proj/.env"),
                      {"toolCall": {"name": "run_command", "args": {"CommandLine": "Get-Content .env"}}},
                      {"toolCall": {"name": "view_file", "args": {"AbsolutePath": "/proj/.env"}}}):
            self.assertIsNotNone(guard.find_violation(event), event)

    def test_allows_examples_and_mentions(self):
        for event in (bash("cat .env.example"), bash("cat .env.sample"), bash("cat .env.template"),
                      bash("cat .envrc"), read("/proj/.env.example"), read("/proj/.env.sample"),
                      read("/proj/.env.template"), read("/proj/.envrc"),
                      bash("echo .env >> .gitignore"), bash("git add .gitignore"),
                      {"tool_name": "Write", "tool_input": {"file_path": ".gitignore", "content": "cat .env"}}):
            self.assertIsNone(guard.find_violation(event), event)

    def test_blocks_destructive_git(self):
        for cmd in ("git push --force", "git push origin main --force", "git commit -m x && git push -f",
                    "git push -uf origin main", "git push --force-with-lease",
                    "git push --force-with-lease=refs/heads/main:abc", "git -C repo push -uf",
                    "git -c user.name=Bot push --force", "git reset --hard HEAD~1",
                    "git clean --force", "git clean -fdx"):
            self.assertIsNotNone(guard.find_violation(bash(cmd)), cmd)
        for cmd in ("git push origin main", "git reset --soft HEAD~1", "git clean -n", "ls -f build",
                    "git log --format=%H", 'git commit -m "docs: forbid git reset --hard"',
                    'git commit -m "fix push -f regex"', "git status",
                    "git push origin main -- --force", "git reset HEAD -- --hard"):
            self.assertIsNone(guard.find_violation(bash(cmd)), cmd)

    def test_unbalanced_quotes_fail_closed(self):
        for cmd in ('cat ".env.production.local', 'grep SECRET ".env.development.local',
                    'type "config\\.env.local', 'git push -uf origin "main',
                    'git push --force-with-lease=main "x', 'git clean --force "dir',
                    'git reset --hard "HEAD~1'):
            self.assertIsNotNone(guard.find_violation(bash(cmd)), cmd)
        for cmd in ('cat ".env.example', 'echo "hello'):
            self.assertIsNone(guard.find_violation(bash(cmd)), cmd)

    def run_guard(self, *args, stdin=""):
        return subprocess.run([sys.executable, str(GUARD), *args], input=stdin, capture_output=True,
                              text=True, encoding="utf-8", check=False)

    def test_exit_contract_per_agent(self):
        event = json.dumps(bash("cat .env"))
        claude = self.run_guard("pre", "claude", stdin=event)
        self.assertEqual(claude.returncode, 2)
        self.assertIn(".env", claude.stderr)
        anti = self.run_guard("pre", "antigravity", stdin=event)
        self.assertEqual(anti.returncode, 0)
        self.assertEqual(json.loads(anti.stdout)["decision"], "deny")
        self.assertEqual(self.run_guard("pre", "codex", stdin=json.dumps(bash("ls"))).returncode, 0)
        self.assertEqual(self.run_guard("pre", "claude", stdin="não é json").returncode, 0)
        self.assertEqual(self.run_guard("desconhecido").returncode, 1)


class StopTest(unittest.TestCase):
    """Hook de fim num projeto git temporário com uma cópia do guard."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / ".agents" / "ideias").mkdir(parents=True)
        shutil.copy(GUARD, self.tmp / ".agents" / "ideias" / "guard.py")
        subprocess.run(["git", "init", "-q"], cwd=self.tmp, check=True)
        self.guard = self.tmp / ".agents" / "ideias" / "guard.py"
        counter = Path(tempfile.gettempdir())
        self.addCleanup(lambda: [p.unlink() for p in counter.glob("ideias-guard-*.count")
                                 if p.name == self.counter_name()])

    def counter_name(self):
        import hashlib
        return f"ideias-guard-{hashlib.sha1(str(self.tmp.resolve()).encode()).hexdigest()[:12]}.count"

    def set_verify(self, cmd):
        (self.tmp / ".agents" / "ideias.json").write_text(json.dumps({"kit_version": "1.5.0", "verify": cmd}),
                                                           encoding="utf-8")

    def stop(self, event=None):
        return subprocess.run([sys.executable, str(self.guard), "stop", "claude"], input=json.dumps(event or {}),
                              capture_output=True, text=True, encoding="utf-8", cwd=self.tmp, check=False)

    def test_no_verify_configured_allows_stop(self):
        self.set_verify("")
        self.assertEqual(self.stop().returncode, 0)

    def test_failing_verify_blocks_until_retry_limit(self):
        self.set_verify(f'"{sys.executable}" -c "import sys; print(\'teste quebrou\'); sys.exit(3)"')
        first = self.stop()
        self.assertEqual(first.returncode, 2)
        self.assertIn("teste quebrou", first.stderr)
        self.assertEqual(self.stop({"stop_hook_active": True}).returncode, 0)  # não prende o agente em loop

    def test_passing_verify_allows_stop(self):
        self.set_verify(f'"{sys.executable}" -c "print(1)"')
        self.assertEqual(self.stop().returncode, 0)

    def test_verify_mode(self):
        self.set_verify(f'"{sys.executable}" -c "import sys; sys.exit(4)"')
        out = subprocess.run([sys.executable, str(self.guard), "verify"], capture_output=True, text=True, check=False)
        self.assertEqual(out.returncode, 4)


if __name__ == "__main__":
    unittest.main()
