import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check  # noqa: E402
import init  # noqa: E402


def levels(found):
    return [level for level, _ in found]


def messages(found):
    return " | ".join(m for _, m in found)


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def copy(self, src):
        # Mantém o mesmo layout do repositório: o exemplo linka ../../template/.
        dst = self.tmp / src
        shutil.copytree(ROOT / src, dst)
        if src != "template":
            shutil.copytree(ROOT / "template", self.tmp / "template")
        return dst

    def test_template_passes_only_in_template_mode(self):
        p = self.copy("template")
        self.assertEqual(check.check(p, template=True), [])
        self.assertIn("FAIL", levels(check.check(p)))

    def test_filled_example_passes(self):
        self.assertEqual(check.check(ROOT / "examples" / "command"), [])

    def test_missing_state_fails(self):
        p = self.copy("examples/command")
        (p / "STATE.md").unlink()
        self.assertIn("STATE.md", messages(check.check(p)))

    def test_empty_next_action_fails(self):
        p = self.copy("examples/command")
        (p / "STATE.md").write_text(
            "# STATE\n\n## Próxima ação\n- \n\n## Bloqueios\n- nenhum\n",
            encoding="utf-8",
        )
        self.assertIn("Próxima ação", messages(check.check(p)))

    def test_long_agents_and_bad_claude_warn(self):
        p = self.copy("examples/command")
        (p / "AGENTS.md").write_text("regra\n" * 200, encoding="utf-8")
        (p / "CLAUDE.md").write_text("cópia das regras\n", encoding="utf-8")
        self.assertEqual(levels(check.check(p)), ["WARN", "WARN"])

    def test_claude_md_with_extra_rules_warns(self):
        p = self.copy("examples/command")
        (p / "CLAUDE.md").write_text(
            "@AGENTS.md\n- regra só do Claude\n", encoding="utf-8"
        )
        self.assertIn("regras próprias", messages(check.check(p)))

    def test_product_md_replaces_project_md(self):
        p = self.copy("examples/command")
        (p / "PROJECT.md").rename(p / "PRODUCT.md")
        for doc in ("README.md", "ROADMAP.md"):  # os dois linkam PROJECT.md
            text = (
                (p / doc)
                .read_text(encoding="utf-8")
                .replace("(PROJECT.md)", "(PRODUCT.md)")
            )
            (p / doc).write_text(text, encoding="utf-8")
        self.assertEqual(check.check(p), [])
        (p / "PRODUCT.md").unlink()
        self.assertIn("PROJECT.md ou PRODUCT.md", messages(check.check(p)))

    def test_dual_project_and_product_md_emits_warn(self):
        p = self.copy("examples/command")
        (p / "PRODUCT.md").write_text("# Produto duplicado\n", encoding="utf-8")
        found = check.check(p)
        self.assertEqual(levels(found), ["WARN"])
        self.assertIn("PROJECT.md e PRODUCT.md", messages(found))

    def test_unfilled_design_fails_only_when_present(self):
        p = self.copy("examples/command")
        (p / "DESIGN.md").unlink()
        (p / "README.md").write_text("# Command\n", encoding="utf-8")
        self.assertEqual(check.check(p), [])
        shutil.copy(ROOT / "template" / "DESIGN.md", p / "DESIGN.md")
        self.assertTrue(any(m.startswith("DESIGN.md") for _, m in check.check(p)))

    def test_broken_link_fails_but_urls_and_code_blocks_are_ignored(self):
        p = self.copy("examples/command")
        (p / "docs" / "notas.md").write_text(
            "[ok](../STATE.md) [web](https://x.dev) [âncora](#a) [quebrado](nao-existe.md)\n"
            "```\n[em código](tambem-nao.md)\n```\n",
            encoding="utf-8",
        )
        found = check.check(p)
        self.assertEqual(levels(found), ["FAIL"])
        self.assertIn("docs/notas.md → nao-existe.md", messages(found))

    def test_skills_must_match_folder_and_mirror(self):
        p = self.copy("template")
        self.assertEqual(check.check_skills(p), [])
        (p / ".claude" / "skills" / "auditar" / "SKILL.md").write_text(
            "divergente", encoding="utf-8"
        )
        self.assertIn("skills divergentes", messages(check.check_skills(p)))
        shutil.rmtree(p / ".claude" / "skills")
        self.assertEqual(levels(check.check_skills(p)), ["WARN"])
        skill = p / ".agents" / "skills" / "auditar" / "SKILL.md"
        skill.write_text(
            skill.read_text(encoding="utf-8").replace("name: auditar", "name: Auditar"),
            encoding="utf-8",
        )
        self.assertIn("'name' deve ser igual à pasta", messages(check.check_skills(p)))

    def test_template_skills_have_no_placeholders(self):
        for skill in (ROOT / "template" / ".agents" / "skills").glob("*/SKILL.md"):
            self.assertIsNone(
                check.PLACEHOLDER.search(skill.read_text(encoding="utf-8")), skill
            )

    def test_empty_verify_warns_outside_template(self):
        p = self.copy("examples/command")
        (p / ".agents" / "ideias.json").write_text(
            '{"kit_version": "1.5.0", "verify": ""}', encoding="utf-8"
        )
        self.assertIn("'verify' vazio", messages(check.check(p)))
        (p / ".agents" / "ideias.json").write_text("{quebrado", encoding="utf-8")
        self.assertIn("JSON inválido", messages(check.check(p)))

    def test_non_string_verify_fails_in_standard_and_template_modes(self):
        invalid_values = [
            ["pytest"],
            None,
            123,
            True,
            {},
        ]
        expected = ("FAIL", '.agents/ideias.json: campo "verify" deve ser uma string')

        standard_project = self.copy("examples/command")
        template_project = self.tmp / "template"

        for template_mode, p in ((False, standard_project), (True, template_project)):
            for value in invalid_values:
                with self.subTest(template=template_mode, verify=value):
                    payload = json.dumps({"kit_version": "1.5.0", "verify": value})
                    (p / ".agents" / "ideias.json").write_text(
                        payload, encoding="utf-8"
                    )
                    found = check.check(p, template=template_mode)
                    self.assertEqual(found, [expected])

    def test_omitted_empty_and_whitespace_verify_in_both_modes(self):
        cases = [
            ("omitted", {"kit_version": "1.5.0"}),
            ("empty", {"kit_version": "1.5.0", "verify": ""}),
            ("whitespace", {"kit_version": "1.5.0", "verify": "   "}),
        ]

        standard_project = self.copy("examples/command")
        template_project = self.tmp / "template"

        for label, payload in cases:
            raw = json.dumps(payload)
            with self.subTest(mode="standard", case=label):
                (standard_project / ".agents" / "ideias.json").write_text(
                    raw, encoding="utf-8"
                )
                found = check.check(standard_project, template=False)
                self.assertEqual(levels(found), ["WARN"])
                self.assertIn("'verify' vazio", messages(found))
            with self.subTest(mode="template", case=label):
                (template_project / ".agents" / "ideias.json").write_text(
                    raw, encoding="utf-8"
                )
                self.assertEqual(check.check(template_project, template=True), [])

    def test_json_output_and_exit_codes(self):
        self.assertEqual(check.main([str(ROOT / "examples" / "command")]), 0)
        self.assertEqual(check.main([str(ROOT / "template")]), 1)
        self.assertEqual(check.main([str(self.tmp / "nao-existe")]), 2)
        self.assertEqual(check.main([]), 2)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            check.main([str(ROOT / "template"), "--json"])
        data = json.loads(buf.getvalue())
        self.assertEqual(data["result"], "FAIL")
        self.assertTrue(data["findings"])

    def test_strict_prints_fail_on_warnings_in_text_and_json_modes(self):
        p = self.copy("examples/command")
        (p / "CLAUDE.md").write_text("@AGENTS.md\n- regra extra\n", encoding="utf-8")

        out_normal = io.StringIO()
        with contextlib.redirect_stdout(out_normal):
            code_normal = check.main([str(p)])
        self.assertEqual(code_normal, 0)
        self.assertIn(f"PASS {p}: 0 falha(s), 1 aviso(s)", out_normal.getvalue())

        out_strict = io.StringIO()
        with contextlib.redirect_stdout(out_strict):
            code_strict = check.main([str(p), "--strict"])
        self.assertEqual(code_strict, 1)
        self.assertIn(f"FAIL {p}: 0 falha(s), 1 aviso(s)", out_strict.getvalue())
        self.assertNotIn(f"PASS {p}:", out_strict.getvalue())

        out_json = io.StringIO()
        with contextlib.redirect_stdout(out_json):
            code_json = check.main([str(p), "--strict", "--json"])
        self.assertEqual(code_json, 1)
        data = json.loads(out_json.getvalue())
        self.assertEqual(data["result"], "FAIL")
        self.assertEqual(data["fails"], 0)
        self.assertEqual(data["warns"], 1)

    def test_unknown_flag_exits_2_and_help_exits_0(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = check.main([str(ROOT / "examples" / "command"), "--stric"])
        self.assertEqual(code, 2)
        self.assertIn("--stric", err.getvalue())

        for flag in ("-h", "--help"):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = check.main([flag])
            self.assertEqual(code, 0)
            self.assertIn("--strict", out.getvalue())

    def test_non_utf8_files_emit_structured_fail_without_traceback(self):
        p = self.copy("examples/command")
        latin1_bytes = "Ação com ç e ã\n".encode("latin-1")
        (p / "docs" / "latin1.md").write_bytes(latin1_bytes)
        (p / "STATE.md").write_bytes(latin1_bytes)
        (p / ".gitignore").write_bytes(latin1_bytes)
        (p / ".agents" / "ideias.json").write_bytes(latin1_bytes)

        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = check.main([str(p)])
        self.assertEqual(code, 1)
        self.assertEqual(err.getvalue(), "")
        output = out.getvalue()
        for rel in ("docs/latin1.md", "STATE.md", ".gitignore", ".agents/ideias.json"):
            self.assertIn(f"FAIL {rel}: arquivo não está em UTF-8", output)
        self.assertEqual(output.count("FAIL STATE.md: arquivo não está em UTF-8"), 1)

    def test_non_utf8_skill_emits_fail(self):
        p = self.copy("template")
        skill_md = p / ".agents" / "skills" / "auditar" / "SKILL.md"
        skill_md.write_bytes("descrição inválida\n".encode("latin-1"))
        found = check.check(p, template=True)
        self.assertIn("FAIL", levels(found))
        self.assertIn(
            ".agents/skills/auditar/SKILL.md: arquivo não está em UTF-8",
            messages(found),
        )

    def test_oserror_emits_fail_without_traceback(self):
        p = self.copy("examples/command")
        with mock.patch.object(
            Path, "read_text", side_effect=PermissionError(13, "Permission denied")
        ):
            found_os = check.check(p)
        self.assertTrue(found_os)
        self.assertTrue(all(lvl == "FAIL" for lvl, _ in found_os))
        self.assertIn("erro ao ler arquivo", messages(found_os))

    def test_placeholder_diagnostics_include_exact_line_numbers_in_text_and_json(self):
        p = self.copy("examples/command")
        (p / "README.md").write_text(
            "# App\n\n{{resumo}}\n\nTexto\n\n{{comando}}\n", encoding="utf-8"
        )
        (p / "AGENTS.md").write_text("# AGENTS\n- {{regra}}\n", encoding="utf-8")

        out_text = io.StringIO()
        with contextlib.redirect_stdout(out_text):
            code_text = check.main([str(p)])
        self.assertEqual(code_text, 1)
        text = out_text.getvalue()
        self.assertIn(
            "FAIL README.md: 2 linha(s) com {{placeholder}} não preenchido (linhas: 3, 7)",
            text,
        )
        self.assertIn(
            "FAIL AGENTS.md: 1 linha(s) com {{placeholder}} não preenchido (linha: 2)",
            text,
        )

        out_json = io.StringIO()
        with contextlib.redirect_stdout(out_json):
            code_json = check.main([str(p), "--json"])
        self.assertEqual(code_json, 1)
        data = json.loads(out_json.getvalue())
        msgs = [f["message"] for f in data["findings"]]
        self.assertIn(
            "README.md: 2 linha(s) com {{placeholder}} não preenchido (linhas: 3, 7)",
            msgs,
        )
        self.assertIn(
            "AGENTS.md: 1 linha(s) com {{placeholder}} não preenchido (linha: 2)", msgs
        )

    def test_empty_verify_warning_is_hook_aware(self):
        p = self.copy("examples/command")
        (p / ".agents" / "ideias.json").write_text(
            '{"kit_version": "1.5.0", "verify": ""}', encoding="utf-8"
        )
        (p / ".claude").mkdir(parents=True, exist_ok=True)
        (p / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
        unwired = messages(check.check(p))
        self.assertIn("python .agents/ideias/guard.py verify", unwired)
        self.assertNotIn("hook de fim", unwired)

        shutil.copy(
            ROOT / "template" / ".claude" / "settings.json",
            p / ".claude" / "settings.json",
        )
        with_hooks = messages(check.check(p))
        self.assertIn("hook de fim", with_hooks)

        for rel in (".claude/settings.json", ".codex/hooks.json", ".agents/hooks.json"):
            target = p / rel
            if target.exists():
                target.unlink()
        without_hooks = messages(check.check(p))
        self.assertIn("python .agents/ideias/guard.py verify", without_hooks)
        self.assertNotIn("hook de fim", without_hooks)

        mini = self.tmp / "minimal_verify"
        init.init_project(mini, minimal=True)
        mini_msgs = messages(check.check(mini))
        self.assertIn("python .agents/ideias/guard.py verify", mini_msgs)
        self.assertNotIn("hook de fim", mini_msgs)

    def test_markdown_files_skips_ignored_dirs_and_preserves_order(self):
        p = self.copy("examples/command")
        (p / "docs" / "z").mkdir(parents=True)
        (p / "docs" / "a.md").write_text("# A\n", encoding="utf-8")
        (p / "docs" / "z" / "b.md").write_text("# B\n", encoding="utf-8")
        (p / "docs" / "pasta.md").mkdir()

        ignored_files = [
            p / "node_modules" / "pkg" / "broken.md",
            p / ".venv" / "lib" / "broken.md",
            p / "docs" / "build" / "broken.md",
            p / "docs" / "z" / "arquivo" / "broken.md",
        ]
        for path in ignored_files:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("[quebrado](nao-existe.md)\n", encoding="utf-8")

        found_files = list(check.markdown_files(p))
        self.assertEqual(found_files, sorted(found_files))
        self.assertIn(p / "docs" / "a.md", found_files)
        self.assertIn(p / "docs" / "z" / "b.md", found_files)
        self.assertNotIn(p / "docs" / "pasta.md", found_files)
        for path in ignored_files:
            self.assertNotIn(path, found_files)
        self.assertEqual(check.check(p), [])

    def test_markdown_files_prunes_skip_dirs_during_os_walk(self):
        p = self.copy("examples/command")
        for path in (
            p / "node_modules" / "pkg" / "deep" / "broken.md",
            p / "docs" / "build" / "sub" / "broken.md",
        ):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("[quebrado](nao-existe.md)\n", encoding="utf-8")

        real_walk = os.walk
        visited: list[Path] = []

        def spy_walk(top, *args, **kwargs):
            for dirpath, dirnames, filenames in real_walk(top, *args, **kwargs):
                visited.append(Path(dirpath))
                yield dirpath, dirnames, filenames

        with mock.patch.object(check.os, "walk", side_effect=spy_walk):
            found_files = list(check.markdown_files(p))

        self.assertTrue(visited)
        for visited_dir in visited:
            rel_parts = visited_dir.relative_to(p).parts
            self.assertFalse(
                any(part in check.SKIP_DIRS for part in rel_parts),
                f"os.walk desceu em pasta ignorada: {visited_dir}",
            )
        self.assertFalse(
            any("node_modules" in f.parts or "build" in f.parts for f in found_files)
        )

    def test_agent_configs_fail_on_invalid_json_non_object_or_non_utf8(self):
        p = self.copy("examples/command")
        for rel in (
            ".claude/settings.json",
            ".codex/hooks.json",
            ".agents/hooks.json",
            ".gemini/settings.json",
        ):
            target = p / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            for label, payload, expected in (
                ("malformed_json", b"{quebrado", "JSON inválido"),
                ("non_object", b"[]", "objeto"),
                ("non_utf8", b"\xff\xfe", "UTF-8"),
            ):
                with self.subTest(config=rel, case=label):
                    target.write_bytes(payload)
                    try:
                        found = check.check(p)
                        self.assertEqual(levels(found), ["FAIL"])
                        self.assertIn(rel, messages(found))
                        self.assertIn(expected, messages(found))
                        self.assertEqual(check.main([str(p)]), 1)
                    finally:
                        target.unlink(missing_ok=True)

    def test_agent_configs_warn_when_hooks_or_gemini_context_unwired(self):
        p = self.copy("examples/command")
        for rel in (
            ".claude/settings.json",
            ".codex/hooks.json",
            ".agents/hooks.json",
        ):
            target = p / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("{}", encoding="utf-8")
        (p / ".gemini").mkdir(parents=True, exist_ok=True)
        (p / ".gemini/settings.json").write_text(
            json.dumps({"context": {"fileName": ["GEMINI.md"]}}), encoding="utf-8"
        )

        found = check.check(p)
        self.assertEqual(levels(found), ["WARN", "WARN", "WARN", "WARN"])
        msgs = messages(found)
        for rel in (
            ".claude/settings.json",
            ".codex/hooks.json",
            ".agents/hooks.json",
        ):
            self.assertIn(rel, msgs)
            self.assertIn(".agents/ideias/guard.py", msgs)
        self.assertIn(".gemini/settings.json", msgs)
        self.assertIn("AGENTS.md", msgs)
        self.assertEqual(check.main([str(p), "--strict"]), 1)

    def test_gemini_string_file_name_agents_md_passes(self):
        p = self.copy("examples/command")
        (p / ".gemini").mkdir(parents=True, exist_ok=True)
        (p / ".gemini/settings.json").write_text(
            json.dumps({"context": {"fileName": "AGENTS.md"}}), encoding="utf-8"
        )
        self.assertEqual(check.check(p), [])

    def test_markdown_code_syntax_tilde_fences_queries_and_percent_encoded_links_pass(
        self,
    ):
        p = self.copy("examples/command")
        (p / "docs" / "guia rapido.md").write_text("# Guia Rápido\n", encoding="utf-8")
        (p / "README.md").write_text(
            "# Projeto\n\n"
            "CI usa `${{ secrets.API_KEY }}` e ${{ github.workflow }}.\n"
            "Exemplo inline: `[nao existe](fantasma.md)` e `` `[outro](fantasma2.md)` `` e `{{ .Values.tag }}`.\n"
            "Links locais: [Estado](STATE.md?plain=1#top) e [Guia](docs/guia%20rapido.md?raw=1#inicio).\n\n"
            "~~~yaml\n"
            "name: ${{ github.workflow }}\n"
            "image: {{ .Values.image }}\n"
            "ref: [falso](nao-existe-tilde.md)\n"
            "~~~\n\n"
            "````markdown\n"
            "```bash\n"
            "echo {{ nao_e_template }}\n"
            "```\n"
            "[falso4](nao-existe-4.md)\n"
            "````\n",
            encoding="utf-8",
        )
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check.main([str(p)])
        self.assertEqual(code, 0, out.getvalue())
        self.assertEqual(check.check(p), [])

    def test_inline_ignore_comments_suppress_placeholders_and_links_without_leaking(
        self,
    ):
        p = self.copy("examples/command")
        (p / "README.md").write_text(
            "# Projeto\n\n"
            "Literal {{placeholder}} na mesma linha. <!-- ideias:ignore-placeholder -->\n"
            "<!-- ideias:ignore-placeholder -->\n"
            "Literal {{outro}} na linha seguinte.\n"
            "Link [exemplo](nao-existe-1.md) na mesma linha. <!-- ideias:ignore-link -->\n"
            "<!-- ideias:ignore-link -->\n"
            "Link [exemplo2](nao-existe-2.md) na linha seguinte.\n"
            "<!-- ideias:ignore-placeholder -->\n"
            "<!-- ideias:ignore-link -->\n"
            "Ambos [{{exemplo3}}](nao-existe-3.md) ignorados.\n",
            encoding="utf-8",
        )
        self.assertEqual(check.check(p), [])

        # Without ignore on subsequent line, errors are still caught (and inline code comment does not suppress)
        (p / "README.md").write_text(
            "# Projeto\n\n"
            "Literal {{ok}} <!-- ideias:ignore-placeholder -->\n"
            "Real {{pendente}} na linha 4.\n"
            "Comente com `<!-- ideias:ignore-placeholder -->` e {{pendente2}} na linha 5.\n"
            "Link [ok](nao-existe-ok.md) <!-- ideias:ignore-link -->\n"
            "Link [quebrado](nao-existe-real.md)\n",
            encoding="utf-8",
        )
        found = check.check(p)
        msgs = messages(found)
        self.assertIn(
            "README.md: 2 linha(s) com {{placeholder}} não preenchido (linhas: 4, 5)",
            msgs,
        )
        self.assertIn("README.md → nao-existe-real.md", msgs)
        self.assertNotIn("nao-existe-ok.md", msgs)

    def test_template_code_placeholders_parity_guardrail(self):
        self.assertEqual(
            check.TEMPLATE_CODE_PLACEHOLDERS, init.TEMPLATE_CODE_PLACEHOLDERS
        )
        extracted: set[str] = set()
        template_root = ROOT / "template"
        doc_names = [n for group in check.CORE for n in group] + list(check.OPTIONAL)
        for name in doc_names:
            path = template_root / name
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            fence_char = ""
            fence_len = 0
            for line in text.splitlines():
                stripped = line.lstrip(" ")
                indent = len(line) - len(stripped)
                if fence_char:
                    if indent <= 3 and check._is_closing_fence(
                        stripped, fence_char, fence_len
                    ):
                        fence_char = ""
                        fence_len = 0
                        continue
                    for match in check.PLACEHOLDER.finditer(line):
                        extracted.add(match.group(0))
                    continue
                opened = check._open_fence(stripped) if indent <= 3 else None
                if opened is not None:
                    fence_char, fence_len = opened
                    continue
                for is_code, seg in check._split_inline_code(line):
                    if is_code:
                        for match in check.PLACEHOLDER.finditer(seg):
                            extracted.add(match.group(0))

        self.assertTrue(extracted)
        self.assertTrue(extracted.issubset(check.TEMPLATE_CODE_PLACEHOLDERS))

        # Fresh copy of template without --template still reports README.md:7-13 and AGENTS.md:6-7
        p = self.copy("template")
        found = check.check(p, template=False)
        msgs = messages(found)
        self.assertIn("README.md:", msgs)
        self.assertIn("AGENTS.md:", msgs)
        readme_hits = check.placeholder_lines(
            (p / "README.md").read_text(encoding="utf-8")
        )
        agents_hits = check.placeholder_lines(
            (p / "AGENTS.md").read_text(encoding="utf-8")
        )
        for line_no in (7, 8, 13):
            self.assertIn(line_no, readme_hits)
        for line_no in (6, 7):
            self.assertIn(line_no, agents_hits)

    def test_placeholder_lines_parity_between_check_and_init(self):
        samples = [
            "# Title\n\n${{ secrets.API_KEY }}\n",
            "```bash\n{{instalar}}\n{{rodar}}\n{{custom_not_template}}\n```\n",
            "~~~yaml\nkey: ${{ github.ref }}\nval: {{ .Values.name }}\n~~~\n",
            "Inline `{{comando}}` and `{{other}}` and `` `{{nested}}` ``.\n",
            "Prose {{placeholder}} <!-- ideias:ignore-placeholder -->\nNext {{real}}\n",
            "<!-- ideias:ignore-placeholder -->\n{{ignored_next}}\n{{caught_after}}\n",
        ]
        for sample in samples:
            with self.subTest(sample=sample):
                self.assertEqual(
                    check.placeholder_lines(sample),
                    init.placeholder_lines(sample),
                )


if __name__ == "__main__":
    unittest.main()
