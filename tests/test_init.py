import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from datetime import date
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

    def test_default_init_omits_design_and_fills_state_date(self):
        dest = self.tmp / "padrao"
        init.init_project(dest, name="Projeto Padrão")
        self.assertFalse((dest / "DESIGN.md").exists())
        state = (dest / "STATE.md").read_text(encoding="utf-8")
        self.assertNotIn("{{AAAA-MM-DD}}", state)
        self.assertIn(f"**Atualizado:** {date.today().isoformat()}", state)

    def test_with_design_creates_design_md_and_no_design_is_compatible_noop(self):
        dest_with = self.tmp / "com_design"
        out_with = io.StringIO()
        with contextlib.redirect_stdout(out_with):
            code_with = init.main([str(dest_with), "--with-design"])
        self.assertEqual(code_with, 0)
        self.assertTrue((dest_with / "DESIGN.md").is_file())
        self.assertIn("DESIGN.md", out_with.getvalue())

        dest_no = self.tmp / "sem_design"
        out_no = io.StringIO()
        with contextlib.redirect_stdout(out_no):
            code_no = init.main([str(dest_no), "--no-design"])
        self.assertEqual(code_no, 0)
        self.assertFalse((dest_no / "DESIGN.md").exists())
        self.assertNotIn("DESIGN.md", out_no.getvalue())

    def test_minimal_init_adapts_agents_and_roadmap_without_dangling_refs(self):
        dest = self.tmp / "minimal_clean"
        init.init_project(dest, name="Minimal Clean", minimal=True)
        agents = (dest / "AGENTS.md").read_text(encoding="utf-8")
        roadmap = (dest / "ROADMAP.md").read_text(encoding="utf-8")
        forbidden = (
            "planejar-feature",
            "cuidar-da-execucao",
            "auditar",
            "fechar-entrega",
            "hook",
            "docs/DECISIONS.md",
        )
        for token in forbidden:
            self.assertNotIn(token, agents.lower() if token == "hook" else agents)
            self.assertNotIn(token, roadmap.lower() if token == "hook" else roadmap)
        self.assertIn("python .agents/ideias/guard.py verify", agents)
        self.assertIn("[PROJECT.md](PROJECT.md)", roadmap)
        self.assertIn("[STATE.md](STATE.md)", roadmap)
        self.assertEqual(check.check(dest, template=True), [])

    def test_next_step_message_lists_all_files_with_unfilled_placeholders(self):
        dest_default = self.tmp / "next_default"
        out_default = io.StringIO()
        with contextlib.redirect_stdout(out_default):
            code = init.main([str(dest_default)])
        self.assertEqual(code, 0)
        next_line = next(line for line in out_default.getvalue().splitlines() if line.startswith("Próximo passo:"))
        for doc in ("PROJECT.md", "AGENTS.md", "STATE.md", "ROADMAP.md", "README.md"):
            self.assertIn(doc, next_line)
        self.assertNotIn("DESIGN.md", next_line)

        dest_design = self.tmp / "next_design"
        out_design = io.StringIO()
        with contextlib.redirect_stdout(out_design):
            code = init.main([str(dest_design), "--with-design"])
        self.assertEqual(code, 0)
        next_line_design = next(line for line in out_design.getvalue().splitlines() if line.startswith("Próximo passo:"))
        for doc in ("PROJECT.md", "AGENTS.md", "STATE.md", "ROADMAP.md", "README.md", "DESIGN.md"):
            self.assertIn(doc, next_line_design)

    def test_help_mentions_guard_and_ideias_json_for_minimal_and_design_flags(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = init.main(["--help"])
        self.assertEqual(code, 0)
        help_text = out.getvalue()
        self.assertIn(".agents/ideias/guard.py", help_text)
        self.assertIn(".agents/ideias.json", help_text)
        self.assertIn("--with-design", help_text)
        self.assertIn("--no-design", help_text)


if __name__ == "__main__":
    unittest.main()
