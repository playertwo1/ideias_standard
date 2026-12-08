import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check  # noqa: E402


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
        (p / "STATE.md").write_text("# STATE\n\n## Próxima ação\n- \n\n## Bloqueios\n- nenhum\n", encoding="utf-8")
        self.assertIn("Próxima ação", messages(check.check(p)))

    def test_long_agents_and_bad_claude_warn(self):
        p = self.copy("examples/command")
        (p / "AGENTS.md").write_text("regra\n" * 200, encoding="utf-8")
        (p / "CLAUDE.md").write_text("cópia das regras\n", encoding="utf-8")
        self.assertEqual(levels(check.check(p)), ["WARN", "WARN"])

    def test_claude_md_with_extra_rules_warns(self):
        p = self.copy("examples/command")
        (p / "CLAUDE.md").write_text("@AGENTS.md\n- regra só do Claude\n", encoding="utf-8")
        self.assertIn("regras próprias", messages(check.check(p)))

    def test_product_md_replaces_project_md(self):
        p = self.copy("examples/command")
        (p / "PROJECT.md").rename(p / "PRODUCT.md")
        for doc in ("README.md", "ROADMAP.md"):  # os dois linkam PROJECT.md
            text = (p / doc).read_text(encoding="utf-8").replace("(PROJECT.md)", "(PRODUCT.md)")
            (p / doc).write_text(text, encoding="utf-8")
        self.assertEqual(check.check(p), [])
        (p / "PRODUCT.md").unlink()
        self.assertIn("PROJECT.md ou PRODUCT.md", messages(check.check(p)))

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
            "```\n[em código](tambem-nao.md)\n```\n", encoding="utf-8")
        found = check.check(p)
        self.assertEqual(levels(found), ["FAIL"])
        self.assertIn("docs/notas.md → nao-existe.md", messages(found))

    def test_skills_must_match_folder_and_mirror(self):
        p = self.copy("template")
        self.assertEqual(check.check_skills(p), [])
        (p / ".claude" / "skills" / "auditar" / "SKILL.md").write_text("divergente", encoding="utf-8")
        self.assertIn("skills divergentes", messages(check.check_skills(p)))
        shutil.rmtree(p / ".claude" / "skills")
        self.assertEqual(levels(check.check_skills(p)), ["WARN"])
        skill = p / ".agents" / "skills" / "auditar" / "SKILL.md"
        skill.write_text(skill.read_text(encoding="utf-8").replace("name: auditar", "name: Auditar"), encoding="utf-8")
        self.assertIn("'name' deve ser igual à pasta", messages(check.check_skills(p)))

    def test_template_skills_have_no_placeholders(self):
        for skill in (ROOT / "template" / ".agents" / "skills").glob("*/SKILL.md"):
            self.assertIsNone(check.PLACEHOLDER.search(skill.read_text(encoding="utf-8")), skill)

    def test_empty_verify_warns_outside_template(self):
        p = self.copy("examples/command")
        (p / ".agents" / "ideias.json").write_text('{"kit_version": "1.5.0", "verify": ""}', encoding="utf-8")
        self.assertIn("'verify' vazio", messages(check.check(p)))
        (p / ".agents" / "ideias.json").write_text("{quebrado", encoding="utf-8")
        self.assertIn("JSON inválido", messages(check.check(p)))

    def test_json_output_and_exit_codes(self):
        self.assertEqual(check.main([str(ROOT / "examples" / "command")]), 0)
        self.assertEqual(check.main([str(ROOT / "template")]), 1)
        self.assertEqual(check.main([str(self.tmp / "nao-existe")]), 2)
        self.assertEqual(check.main([]), 2)
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            check.main([str(ROOT / "template"), "--json"])
        data = json.loads(buf.getvalue())
        self.assertEqual(data["result"], "FAIL")
        self.assertTrue(data["findings"])


if __name__ == "__main__":
    unittest.main()
