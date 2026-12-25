import contextlib
import io
import json
import os
import shlex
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
        config = json.loads(
            (ROOT / "template" / ".agents" / "ideias.json").read_text(encoding="utf-8")
        )
        self.assertEqual(config["kit_version"], version)
        self.assertIn(f"/v{version}/", init.__doc__)

    def test_full_init_creates_docs_skills_hooks_and_checker(self):
        dest = self.tmp / "meu_projeto"
        init.init_project(dest, name="Meu Projeto")
        for rel in (
            "README.md",
            "PROJECT.md",
            "ROADMAP.md",
            "STATE.md",
            "AGENTS.md",
            "CLAUDE.md",
            ".gitignore",
            ".gemini/settings.json",
            ".claude/settings.json",
            ".codex/hooks.json",
            ".codex/rules/ideias.rules",
            ".agents/hooks.json",
            ".agents/ideias.json",
            ".agents/ideias/guard.py",
            ".agents/ideias/check.py",
            ".agents/skills/auditar/SKILL.md",
            ".claude/skills/auditar/SKILL.md",
        ):
            self.assertTrue((dest / rel).is_file(), rel)
        self.assertFalse(list(dest.rglob("__pycache__")))
        self.assertIn(
            "# PROJECT — Meu Projeto", (dest / "PROJECT.md").read_text(encoding="utf-8")
        )
        self.assertEqual(
            (dest / ".agents/ideias/check.py").read_bytes(),
            (ROOT / "scripts/check.py").read_bytes(),
        )
        hooks = (dest / ".claude/settings.json").read_text(encoding="utf-8")
        self.assertIn('"python ' if os.name == "nt" else '"python3 ', hooks)
        for rel in (
            ".claude/settings.json",
            ".codex/hooks.json",
            ".agents/hooks.json",
            ".gemini/settings.json",
        ):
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
        (dest / ".agents/ideias.json").write_text(
            '{"kit_version": "1.4.0", "verify": "make test"}', encoding="utf-8"
        )
        (dest / ".agents/ideias/check.py").write_text("# velho", encoding="utf-8")
        (dest / ".agents/ideias/guard.py").write_text("# guard velho", encoding="utf-8")
        updated: list[str] = []
        created: list[str] = []
        kept = init.init_project(
            dest, force=True, no_design=True, updated=updated, created=created
        )
        self.assertTrue((dest / "PROJECT.md").is_file())
        self.assertIn("PROJECT.md", created)
        self.assertEqual(sorted(kept), ["README.md"])
        self.assertEqual(
            sorted(updated),
            [
                ".agents/ideias.json",
                ".agents/ideias/check.py",
                ".agents/ideias/guard.py",
            ],
        )
        self.assertEqual((dest / "README.md").read_text(encoding="utf-8"), "meu readme")
        self.assertEqual((dest / "DESIGN.md").read_text(encoding="utf-8"), "meu design")
        config = json.loads((dest / ".agents/ideias.json").read_text(encoding="utf-8"))
        self.assertEqual(
            config, {"kit_version": init.KIT_VERSION, "verify": "make test"}
        )
        self.assertEqual(
            (dest / ".agents/ideias/check.py").read_bytes(),
            (ROOT / "scripts/check.py").read_bytes(),
        )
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
        self.assertIn("arquivos inalterados (use --verbose para listar)", stdout)
        self.assertNotIn("mantido (já existia): README.md", stdout)
        self.assertNotIn("mantido (já existia): .agents/ideias/guard.py", stdout)

        out_verbose = io.StringIO()
        with contextlib.redirect_stdout(out_verbose):
            code_verbose = init.main([str(dest), "--force", "--verbose"])
        self.assertEqual(code_verbose, 0)
        verbose_stdout = out_verbose.getvalue()
        self.assertNotIn("atualizado (kit):", verbose_stdout)
        self.assertIn("mantido (já existia): README.md", verbose_stdout)
        self.assertIn("mantido (já existia): .agents/ideias/guard.py", verbose_stdout)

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
            (
                OSError(13, "Permission denied", str(dest)),
                "erro de sistema de arquivos",
            ),
        ]
        for exc, expected in cases:
            err = io.StringIO()
            with (
                mock.patch.object(init, "init_project", side_effect=exc),
                contextlib.redirect_stderr(err),
            ):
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
        next_line = next(
            line
            for line in out_default.getvalue().splitlines()
            if line.startswith("Próximo passo:")
        )
        for doc in ("PROJECT.md", "AGENTS.md", "STATE.md", "ROADMAP.md", "README.md"):
            self.assertIn(doc, next_line)
        self.assertNotIn("DESIGN.md", next_line)

        dest_design = self.tmp / "next_design"
        out_design = io.StringIO()
        with contextlib.redirect_stdout(out_design):
            code = init.main([str(dest_design), "--with-design"])
        self.assertEqual(code, 0)
        next_line_design = next(
            line
            for line in out_design.getvalue().splitlines()
            if line.startswith("Próximo passo:")
        )
        for doc in (
            "PROJECT.md",
            "AGENTS.md",
            "STATE.md",
            "ROADMAP.md",
            "README.md",
            "DESIGN.md",
        ):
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

    def test_regular_file_target_is_rejected_with_value_error(self):
        file_target = self.tmp / "arquivo_existente.txt"
        file_target.write_text("conteudo original", encoding="utf-8")

        for force in (False, True):
            with self.assertRaises(ValueError) as ctx:
                init.init_project(file_target, force=force)
            self.assertIn("não é uma pasta", str(ctx.exception))

            err = io.StringIO()
            argv = [str(file_target), "--force"] if force else [str(file_target)]
            with contextlib.redirect_stderr(err):
                code = init.main(argv)
            self.assertEqual(code, 1)
            self.assertIn("não é uma pasta", err.getvalue())
            self.assertEqual(
                file_target.read_text(encoding="utf-8"), "conteudo original"
            )

    def test_next_step_check_command_adapts_to_subdirectory_spaces_and_cwd(self):
        prev_cwd = Path.cwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, prev_cwd)

        # Subdirectory target
        out_sub = io.StringIO()
        with contextlib.redirect_stdout(out_sub):
            code_sub = init.main(["meu-projeto"])
        self.assertEqual(code_sub, 0)
        next_sub = next(
            line
            for line in out_sub.getvalue().splitlines()
            if line.startswith("Próximo passo:")
        )
        self.assertIn(
            "confira com: python meu-projeto/.agents/ideias/check.py meu-projeto",
            next_sub,
        )
        self.assertIn('defina "verify" em .agents/ideias.json', next_sub)

        # Target path with spaces (quoted via shlex.quote)
        out_space = io.StringIO()
        with contextlib.redirect_stdout(out_space):
            code_space = init.main(["meu projeto"])
        self.assertEqual(code_space, 0)
        next_space = next(
            line
            for line in out_space.getvalue().splitlines()
            if line.startswith("Próximo passo:")
        )
        expected_cmd = "python 'meu projeto/.agents/ideias/check.py' 'meu projeto'"
        self.assertIn(f"confira com: {expected_cmd}", next_space)
        tokens = shlex.split(expected_cmd)
        self.assertEqual(
            tokens, ["python", "meu projeto/.agents/ideias/check.py", "meu projeto"]
        )
        self.assertTrue((self.tmp / tokens[1]).is_file())
        self.assertTrue((self.tmp / tokens[2]).is_dir())

        # Current-directory target
        cwd_target = self.tmp / "atual"
        cwd_target.mkdir()
        os.chdir(cwd_target)
        out_cwd = io.StringIO()
        with contextlib.redirect_stdout(out_cwd):
            code_cwd = init.main(["."])
        self.assertEqual(code_cwd, 0)
        next_cwd = next(
            line
            for line in out_cwd.getvalue().splitlines()
            if line.startswith("Próximo passo:")
        )
        self.assertIn("confira com: python .agents/ideias/check.py .", next_cwd)

    def test_force_with_verify_set_omits_verify_prompt_and_handles_unset_fallbacks(
        self,
    ):
        dest = self.tmp / "com_verify"
        init.init_project(dest)
        (dest / ".agents/ideias.json").write_text(
            json.dumps({"kit_version": "1.4.0", "verify": "python -m unittest"}),
            encoding="utf-8",
        )

        # Verify set, placeholders still pending
        out_pending = io.StringIO()
        with contextlib.redirect_stdout(out_pending):
            code_pending = init.main([str(dest), "--force"])
        self.assertEqual(code_pending, 0)
        next_pending = next(
            line
            for line in out_pending.getvalue().splitlines()
            if line.startswith("Próximo passo:")
        )
        self.assertIn("preencha ", next_pending)
        self.assertNotIn('defina "verify"', next_pending)
        self.assertIn(f"e confira com: {init.format_check_command(dest)}", next_pending)

        # Verify set, no pending placeholders
        for doc in init.CHECKED_DOCS:
            p = dest / doc
            if p.is_file():
                p.write_text("# preenchido\n", encoding="utf-8")
        out_clean = io.StringIO()
        with contextlib.redirect_stdout(out_clean):
            code_clean = init.main([str(dest), "--force"])
        self.assertEqual(code_clean, 0)
        next_clean = next(
            line
            for line in out_clean.getvalue().splitlines()
            if line.startswith("Próximo passo:")
        )
        self.assertEqual(
            next_clean, f"Próximo passo: confira com: {init.format_check_command(dest)}"
        )

        # Whitespace-only verify, missing file, and unreadable file fall back to unset
        (dest / ".agents/ideias.json").write_text(
            json.dumps({"kit_version": init.KIT_VERSION, "verify": "   "}),
            encoding="utf-8",
        )
        self.assertFalse(init.has_verify_command(dest))
        out_ws = io.StringIO()
        with contextlib.redirect_stdout(out_ws):
            code_ws = init.main([str(dest), "--force"])
        self.assertEqual(code_ws, 0)
        next_ws = next(
            line
            for line in out_ws.getvalue().splitlines()
            if line.startswith("Próximo passo:")
        )
        self.assertIn('defina "verify" em .agents/ideias.json', next_ws)

        missing_dir = self.tmp / "sem_config"
        missing_dir.mkdir()
        self.assertFalse(init.has_verify_command(missing_dir))

        (dest / ".agents/ideias.json").write_bytes(b"\xff\xfe")
        self.assertFalse(init.has_verify_command(dest))

    def test_force_with_product_md_skips_project_md_and_passes_check(self):
        dest = self.tmp / "com_product"
        dest.mkdir()
        (dest / "PRODUCT.md").write_text(
            "# Produto\n\nVisão do produto.\n", encoding="utf-8"
        )
        (dest / "README.md").write_text(
            "# Produto\n\nVer [PRODUCT.md](PRODUCT.md).\n", encoding="utf-8"
        )
        (dest / "AGENTS.md").write_text(
            "# AGENTS\n\nComece por `STATE.md`.\n", encoding="utf-8"
        )
        (dest / "ROADMAP.md").write_text(
            "# ROADMAP\n\n**Visão:** [PRODUCT.md](PRODUCT.md)\n", encoding="utf-8"
        )
        (dest / "STATE.md").write_text(
            "# STATE\n\n**Atualizado:** 2026-12-23\n\n## Próxima ação\n- Seguir plano.\n",
            encoding="utf-8",
        )
        (dest / ".gitignore").write_text(".env\n", encoding="utf-8")
        (dest / ".agents").mkdir()
        (dest / ".agents/ideias.json").write_text(
            json.dumps({"kit_version": "1.5.0", "verify": "python -m unittest"}),
            encoding="utf-8",
        )

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = init.main([str(dest), "--force"])
        self.assertEqual(code, 0)
        stdout = out.getvalue()
        self.assertFalse((dest / "PROJECT.md").exists())
        self.assertEqual(
            (dest / "PRODUCT.md").read_text(encoding="utf-8"),
            "# Produto\n\nVisão do produto.\n",
        )
        self.assertIn("atualizado (kit): .agents/ideias.json", stdout)
        self.assertIn("criado: CLAUDE.md", stdout)
        self.assertIn("arquivos inalterados (use --verbose para listar)", stdout)
        self.assertNotIn("mantido (já existia): PRODUCT.md", stdout)
        next_line = next(
            line for line in stdout.splitlines() if line.startswith("Próximo passo:")
        )
        self.assertNotIn("PROJECT.md", next_line)
        self.assertEqual(check.check(dest), [])

        out_verbose = io.StringIO()
        with contextlib.redirect_stdout(out_verbose):
            code_verbose = init.main([str(dest), "--force", "--verbose"])
        self.assertEqual(code_verbose, 0)
        self.assertIn("mantido (já existia): PRODUCT.md", out_verbose.getvalue())

    def test_force_with_product_md_and_no_roadmap_adapts_links_in_both_modes(self):
        for minimal in (False, True):
            with self.subTest(minimal=minimal):
                dest = self.tmp / f"product_no_roadmap_{'min' if minimal else 'full'}"
                dest.mkdir()
                (dest / "PRODUCT.md").write_text(
                    "# Produto\n\nVisão existente.\n", encoding="utf-8"
                )
                kept = init.init_project(dest, force=True, minimal=minimal)
                self.assertIn("PRODUCT.md", kept)
                self.assertFalse((dest / "PROJECT.md").exists())
                roadmap = (dest / "ROADMAP.md").read_text(encoding="utf-8")
                self.assertIn("[PRODUCT.md](PRODUCT.md)", roadmap)
                self.assertIn("`PRODUCT.md`", roadmap)
                self.assertNotIn("PROJECT.md", roadmap)
                self.assertEqual(check.broken_links(dest), [])
                self.assertEqual(check.check(dest, template=True), [])

    def test_force_merges_existing_agent_configs_non_destructively_and_idempotently(
        self,
    ):
        dest = self.tmp / "adotar_existente"
        (dest / ".claude").mkdir(parents=True)
        (dest / ".codex").mkdir(parents=True)
        (dest / ".agents").mkdir(parents=True)
        (dest / ".gemini").mkdir(parents=True)

        (dest / ".claude/settings.json").write_text(
            json.dumps(
                {
                    "customFlag": True,
                    "permissions": {
                        "allow": ["Read(*)"],
                        "deny": ["Read(./.env)", "Read(./secrets.txt)"],
                    },
                    "hooks": {
                        "PreToolUse": [
                            {
                                "matcher": "Write",
                                "hooks": [
                                    {"type": "command", "command": "echo user-hook"}
                                ],
                            }
                        ]
                    },
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        (dest / ".codex/hooks.json").write_text(
            json.dumps({"owner": "team", "hooks": {"Stop": []}}, indent=2),
            encoding="utf-8",
        )
        (dest / ".agents/hooks.json").write_text(
            json.dumps(
                {
                    "custom-group": {
                        "PreToolUse": [
                            {
                                "matcher": ".*",
                                "hooks": [{"type": "command", "command": "echo keep"}],
                            }
                        ]
                    }
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        (dest / ".gemini/settings.json").write_text(
            json.dumps(
                {"theme": "dark", "context": {"fileName": "GEMINI.md"}}, indent=2
            ),
            encoding="utf-8",
        )

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = init.main([str(dest), "--force"])
        self.assertEqual(code, 0)
        stdout = out.getvalue()
        for rel in (
            ".agents/hooks.json",
            ".claude/settings.json",
            ".codex/hooks.json",
            ".gemini/settings.json",
        ):
            self.assertIn(f"mesclado (config): {rel}", stdout)
            self.assertNotIn(f"mantido (já existia): {rel}", stdout)

        claude = json.loads((dest / ".claude/settings.json").read_text("utf-8"))
        self.assertTrue(claude["customFlag"])
        self.assertEqual(claude["permissions"]["allow"], ["Read(*)"])
        self.assertIn("Read(./secrets.txt)", claude["permissions"]["deny"])
        self.assertEqual(claude["permissions"]["deny"].count("Read(./.env)"), 1)
        self.assertIn("Bash(git reset --hard *)", claude["permissions"]["deny"])
        self.assertEqual(len(claude["hooks"]["PreToolUse"]), 2)
        self.assertEqual(len(claude["hooks"]["Stop"]), 1)

        codex = json.loads((dest / ".codex/hooks.json").read_text("utf-8"))
        self.assertEqual(codex["owner"], "team")
        self.assertEqual(len(codex["hooks"]["PreToolUse"]), 1)
        self.assertEqual(len(codex["hooks"]["Stop"]), 1)

        anti = json.loads((dest / ".agents/hooks.json").read_text("utf-8"))
        self.assertIn("custom-group", anti)
        self.assertIn("ideias-guard", anti)
        self.assertEqual(len(anti["ideias-guard"]["PreToolUse"]), 1)
        self.assertEqual(len(anti["ideias-guard"]["Stop"]), 1)

        gemini = json.loads((dest / ".gemini/settings.json").read_text("utf-8"))
        self.assertEqual(gemini["theme"], "dark")
        self.assertEqual(gemini["context"]["fileName"], ["GEMINI.md", "AGENTS.md"])

        self.assertEqual(check.check(dest, template=True), [])

        # Second --force is idempotent and leaves configs untouched
        snapshots = {
            rel: (dest / rel).read_text(encoding="utf-8")
            for rel in (
                ".claude/settings.json",
                ".codex/hooks.json",
                ".agents/hooks.json",
                ".gemini/settings.json",
            )
        }
        out2 = io.StringIO()
        with contextlib.redirect_stdout(out2):
            code2 = init.main([str(dest), "--force"])
        self.assertEqual(code2, 0)
        stdout2 = out2.getvalue()
        self.assertNotIn("mesclado (config):", stdout2)
        self.assertNotIn("atualizado (kit):", stdout2)
        self.assertNotIn("criado:", stdout2)
        self.assertIn("arquivos inalterados (use --verbose para listar)", stdout2)
        for rel, before in snapshots.items():
            self.assertEqual((dest / rel).read_text(encoding="utf-8"), before)
            self.assertNotIn(f"mantido (já existia): {rel}", stdout2)

        out_verbose = io.StringIO()
        with contextlib.redirect_stdout(out_verbose):
            code_verbose = init.main([str(dest), "--force", "--verbose"])
        self.assertEqual(code_verbose, 0)
        for rel in snapshots:
            self.assertIn(f"mantido (já existia): {rel}", out_verbose.getvalue())

    def test_force_merge_adapts_python_command_on_windows(self):
        dest = self.tmp / "win_merge"
        (dest / ".claude").mkdir(parents=True)
        (dest / ".claude/settings.json").write_text('{"custom": 1}\n', encoding="utf-8")
        with mock.patch.object(init.os, "name", "nt"):
            merged: list[str] = []
            init.init_project(dest, force=True, merged=merged)
        self.assertIn(".claude/settings.json", merged)
        raw = (dest / ".claude/settings.json").read_text(encoding="utf-8")
        self.assertIn('"python ', raw)
        self.assertNotIn('"python3 ', raw)

    def test_force_warns_and_preserves_malformed_or_incompatible_agent_configs(self):
        dest = self.tmp / "malformed_configs"
        (dest / ".claude").mkdir(parents=True)
        (dest / ".gemini").mkdir(parents=True)
        bad_claude = "{\n  // comentario\n  broken\n}\n"
        bad_gemini = json.dumps({"context": {"fileName": 123}})
        (dest / ".claude/settings.json").write_text(bad_claude, encoding="utf-8")
        (dest / ".gemini/settings.json").write_text(bad_gemini, encoding="utf-8")

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = init.main([str(dest), "--force"])
        self.assertEqual(code, 0)
        stdout = out.getvalue()
        self.assertEqual(
            (dest / ".claude/settings.json").read_text(encoding="utf-8"), bad_claude
        )
        self.assertEqual(
            (dest / ".gemini/settings.json").read_text(encoding="utf-8"), bad_gemini
        )
        self.assertIn(
            "aviso: .claude/settings.json não pôde ser mesclado",
            stdout,
        )
        self.assertIn(
            "aviso: .gemini/settings.json não pôde ser mesclado",
            stdout,
        )
        next_line = next(
            line for line in stdout.splitlines() if line.startswith("Próximo passo:")
        )
        self.assertIn("mescle manualmente", next_line)
        self.assertIn(".claude/settings.json", next_line)
        self.assertIn(".gemini/settings.json", next_line)

    def test_minimal_force_skips_hooks_but_merges_existing_gemini_settings(self):
        dest = self.tmp / "minimal_gemini"
        (dest / ".gemini").mkdir(parents=True)
        (dest / ".gemini/settings.json").write_text(
            json.dumps({"context": {"fileName": ["GEMINI.md"]}}), encoding="utf-8"
        )
        merged: list[str] = []
        init.init_project(dest, force=True, minimal=True, merged=merged)
        self.assertEqual(merged, [".gemini/settings.json"])
        self.assertFalse((dest / ".claude").exists())
        self.assertFalse((dest / ".codex").exists())
        self.assertFalse((dest / ".agents/hooks.json").exists())
        gemini = json.loads((dest / ".gemini/settings.json").read_text("utf-8"))
        self.assertEqual(gemini["context"]["fileName"], ["GEMINI.md", "AGENTS.md"])
        self.assertEqual(check.check(dest, template=True), [])

    def test_force_preflight_malformed_ideias_json_writes_zero_files(self):
        cases = [
            ("invalid_json", b"{quebrado", "JSON inválido"),
            ("non_utf8", b"\xff\xfe", "UTF-8"),
            ("non_object", b"[]", "objeto JSON"),
        ]
        for label, payload, expected in cases:
            with self.subTest(case=label):
                dest = self.tmp / f"preflight_{label}"
                (dest / ".agents").mkdir(parents=True)
                (dest / ".agents/ideias.json").write_bytes(payload)

                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    code = init.main([str(dest), "--force"])
                self.assertEqual(code, 1)
                self.assertIn(expected, err.getvalue())
                files_on_disk = sorted(
                    p.relative_to(dest).as_posix()
                    for p in dest.rglob("*")
                    if p.is_file()
                )
                self.assertEqual(files_on_disk, [".agents/ideias.json"])

    def test_force_noop_preserves_kit_scripts_without_rewriting_and_collapses_output(
        self,
    ):
        dest = self.tmp / "noop_force"
        init.init_project(dest)
        old_ts = 1_700_000_000
        for rel in (".agents/ideias/check.py", ".agents/ideias/guard.py"):
            os.utime(dest / rel, (old_ts, old_ts))

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = init.main([str(dest), "--force"])
        self.assertEqual(code, 0)
        stdout = out.getvalue()
        self.assertNotIn("atualizado (kit):", stdout)
        self.assertNotIn("criado:", stdout)
        self.assertNotIn("mesclado (config):", stdout)
        self.assertEqual(stdout.count("mantido (já existia):"), 1)
        self.assertIn("arquivos inalterados (use --verbose para listar)", stdout)
        for rel in (".agents/ideias/check.py", ".agents/ideias/guard.py"):
            self.assertEqual(int((dest / rel).stat().st_mtime), old_ts)

    def test_force_minimal_ignores_code_expressions_and_ignore_comments_in_kept_docs(
        self,
    ):
        dest = self.tmp / "kept_markdown"
        dest.mkdir()
        (dest / "README.md").write_text(
            "# Projeto Existente\n\n"
            "Token no CI: `${{ secrets.TOKEN }}` e `{{ .Values.image }}`.\n"
            "Exemplo literal: {{placeholder}} <!-- ideias:ignore-placeholder -->\n"
            "```yaml\n"
            "env:\n"
            "  API_KEY: ${{ secrets.API_KEY }}\n"
            "  IMAGE: {{ .Values.image }}\n"
            "```\n",
            encoding="utf-8",
        )
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = init.main([str(dest), "--force", "--minimal"])
        self.assertEqual(code, 0)
        next_line = next(
            line
            for line in out.getvalue().splitlines()
            if line.startswith("Próximo passo:")
        )
        self.assertNotIn("README.md", next_line)
        self.assertIn("PROJECT.md", next_line)


if __name__ == "__main__":
    unittest.main()
