import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from urllib.error import URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check  # noqa: E402
import init  # noqa: E402


class InitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_kit_version_matches_version_file_and_template(self):
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(init.KIT_VERSION, version)
        config = json.loads((ROOT / "template" / ".agents" / "ideias.json").read_text(encoding="utf-8"))
        self.assertEqual(config["kit_version"], version)
        self.assertIn(f"/v{version}/", init.__doc__)

    def test_full_init_creates_docs_skills_hooks_and_checker(self):
        dest = self.tmp / "meu_projeto"
        init.init_project(dest, name="Meu Projeto")
        for rel in ("README.md", "PROJECT.md", "ROADMAP.md", "STATE.md", "AGENTS.md", "CLAUDE.md", ".gitignore",
                    ".gemini/settings.json", ".claude/settings.json", ".codex/hooks.json", ".codex/rules/ideias.rules",
                    ".agents/hooks.json", ".agents/ideias.json", ".agents/ideias/guard.py", ".agents/ideias/check.py",
                    ".agents/skills/auditar/SKILL.md", ".claude/skills/auditar/SKILL.md"):
            self.assertTrue((dest / rel).is_file(), rel)
        self.assertFalse(list(dest.rglob("__pycache__")))
        self.assertIn("# PROJECT — Meu Projeto", (dest / "PROJECT.md").read_text(encoding="utf-8"))
        self.assertEqual((dest / ".agents/ideias/check.py").read_bytes(), (ROOT / "scripts/check.py").read_bytes())
        hooks = (dest / ".claude/settings.json").read_text(encoding="utf-8")
        self.assertIn('"python ' if os.name == "nt" else '"python3 ', hooks)
        for rel in (".claude/settings.json", ".codex/hooks.json", ".agents/hooks.json", ".gemini/settings.json"):
            json.loads((dest / rel).read_text(encoding="utf-8"))
        self.assertEqual(check.check(dest, template=True), [])

    def test_minimal_init_skips_skills_and_hooks(self):
        dest = self.tmp / "mini"
        init.init_project(dest, minimal=True)
        self.assertTrue((dest / "AGENTS.md").is_file())
        self.assertTrue((dest / ".agents/ideias/check.py").is_file())
        self.assertTrue((dest / ".gemini/settings.json").is_file())
        self.assertFalse((dest / ".agents/skills").exists())
        self.assertFalse((dest / ".claude").exists())
        self.assertFalse((dest / "DESIGN.md").exists())
        self.assertEqual(check.check(dest, template=True), [])

    def test_no_design_flag_removes_design_md(self):
        dest = self.tmp / "api_projeto"
        init.init_project(dest, no_design=True)
        self.assertFalse((dest / "DESIGN.md").exists())
        self.assertTrue((dest / "PROJECT.md").is_file())

    def test_force_adds_missing_keeps_existing_and_upgrades_kit_files(self):
        dest = self.tmp / "ocupado"
        dest.mkdir()
        (dest / "arquivo.txt").write_text("conteudo", encoding="utf-8")
        with self.assertRaises(ValueError):
            init.init_project(dest, force=False)

        (dest / "README.md").write_text("meu readme", encoding="utf-8")
        (dest / "DESIGN.md").write_text("meu design", encoding="utf-8")
        (dest / ".agents/ideias").mkdir(parents=True)
        (dest / ".agents/ideias.json").write_text('{"kit_version": "1.4.0", "verify": "make test"}', encoding="utf-8")
        (dest / ".agents/ideias/check.py").write_text("# velho", encoding="utf-8")
        (dest / ".agents/ideias/guard.py").write_text("# guard velho", encoding="utf-8")
        updated = []
        kept = init.init_project(dest, force=True, no_design=True, updated=updated)
        self.assertTrue((dest / "PROJECT.md").is_file())
        self.assertEqual(sorted(kept), [".agents/ideias.json", "README.md"])
        self.assertEqual(sorted(updated), [".agents/ideias/check.py", ".agents/ideias/guard.py"])
        self.assertEqual((dest / "README.md").read_text(encoding="utf-8"), "meu readme")
        self.assertEqual((dest / "DESIGN.md").read_text(encoding="utf-8"), "meu design")
        config = json.loads((dest / ".agents/ideias.json").read_text(encoding="utf-8"))
        self.assertEqual(config, {"kit_version": init.KIT_VERSION, "verify": "make test"})
        self.assertEqual((dest / ".agents/ideias/check.py").read_bytes(), (ROOT / "scripts/check.py").read_bytes())
        self.assertEqual(
            (dest / ".agents/ideias/guard.py").read_bytes(),
            (ROOT / "template/.agents/ideias/guard.py").read_bytes(),
        )

    def test_force_cli_reports_updated_and_kept_files(self):
        dest = self.tmp / "upgrade_cli"
        init.init_project(dest)
        (dest / ".agents/ideias/check.py").write_text("# velho", encoding="utf-8")
        (dest / ".agents/ideias/guard.py").write_text("# guard velho", encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = init.main([str(dest), "--force"])
        self.assertEqual(code, 0)
        stdout = out.getvalue()
        self.assertIn("atualizado (kit): .agents/ideias/check.py", stdout)
        self.assertIn("atualizado (kit): .agents/ideias/guard.py", stdout)
        self.assertIn("mantido (já existia): README.md", stdout)
        self.assertNotIn("mantido (já existia): .agents/ideias/guard.py", stdout)

    def test_force_fails_on_malformed_ideias_json(self):
        dest = self.tmp / "bad_json"
        init.init_project(dest)
        (dest / ".agents/ideias.json").write_text("{quebrado", encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = init.main([str(dest), "--force"])
        self.assertEqual(code, 1)
        self.assertIn(".agents/ideias.json", err.getvalue())
        self.assertIn("JSON inválido", err.getvalue())

        (dest / ".agents/ideias.json").write_text("[]", encoding="utf-8")
        err_list = io.StringIO()
        with contextlib.redirect_stderr(err_list):
            code_list = init.main([str(dest), "--force"])
        self.assertEqual(code_list, 1)
        self.assertIn("objeto JSON", err_list.getvalue())

    def test_categorized_errors_print_recovery_messages(self):
        dest = self.tmp / "err_projeto"
        cases = [
            (URLError("connection refused"), "erro de rede"),
            (zipfile.BadZipFile("not a zip"), "ZIP"),
            (OSError(13, "Permission denied", str(dest)), "erro de sistema de arquivos"),
        ]
        for exc, expected in cases:
            err = io.StringIO()
            with mock.patch.object(init, "init_project", side_effect=exc), contextlib.redirect_stderr(err):
                code = init.main([str(dest)])
            self.assertEqual(code, 1)
            self.assertIn(expected, err.getvalue())
            self.assertIn("Próximo passo:", err.getvalue())

    def test_cli_exit_codes(self):
        dest = self.tmp / "cli_projeto"
        self.assertEqual(init.main([str(dest), "--name", "CLI Projeto"]), 0)
        self.assertEqual(init.main([str(dest)]), 1)  # pasta não vazia sem force
        self.assertEqual(init.main([str(dest), "--force"]), 0)
        self.assertEqual(init.main([]), 2)  # falta argumento obrigatório


if __name__ == "__main__":
    unittest.main()
