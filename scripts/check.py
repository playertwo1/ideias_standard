#!/usr/bin/env python3
"""Confere se um projeto segue o kit do Ideias Standard (somente leitura).

Uso: python check.py <projeto> [--template] [--strict] [--json]
Saída: 0 OK, 1 falhou (ou aviso com --strict), 2 erro de uso.
Não substitui testes, lint ou build do projeto.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

# Cada item aceita nomes alternativos: projetos podem divergir (ex.: PRODUCT.md exigido por ferramenta de design).
CORE = [("README.md",), ("AGENTS.md",), ("PROJECT.md", "PRODUCT.md"), ("ROADMAP.md",), ("STATE.md",)]
OPTIONAL = ["DESIGN.md"]  # conferido só se existir (projeto sem interface não tem)
PLACEHOLDER = re.compile(r"\{\{[^{}\n]*\}\}")
NEXT_ACTION = re.compile(r"^#+\s*(pr[oó]xima a[cç][aã]o|next action)", re.I | re.M)
UPDATED = re.compile(r"\*\*Atualizado:\*\*\s*(\d{4}-\d{2}-\d{2})")
LINK = re.compile(r"(?<!!)\[[^\]\n]*\]\(([^)\s]+)\)")
AGENTS_MAX_LINES = 120  # contexto permanente demais reduz acerto e encarece (docs/PESQUISA.md)
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "dist", "build", "__pycache__", "arquivo"}
SKILL_NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SKILL_MIRRORS = (".agents/skills", ".claude/skills")  # Codex/Antigravity e Claude Code


def markdown_files(root: Path):
    for path in sorted(root.rglob("*.md")):
        rel = path.relative_to(root).parts
        if not any(p in SKIP_DIRS for p in rel[:-1]):
            yield path


def broken_links(root: Path) -> list[str]:
    bad = []
    for md in markdown_files(root):
        text = re.sub(r"```.*?```", "", md.read_text(encoding="utf-8"), flags=re.S)
        for target in LINK.findall(text):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("#") or "{{" in target:
                continue
            path = target.split("#", 1)[0]
            if path and not (md.parent / path).exists():
                bad.append(f"{md.relative_to(root).as_posix()} → {target}")
    return bad


def frontmatter(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    fields = {}
    for line in text[3:end].splitlines() if end > 0 else []:
        if ":" in line and not line.startswith((" ", "\t")):
            k, v = line.split(":", 1)
            fields[k.strip()] = v.strip().strip("\"'")
    return fields


def check_skills(root: Path) -> list[tuple[str, str]]:
    found = []
    trees = {m: root / m for m in SKILL_MIRRORS if (root / m).is_dir()}
    for mirror, tree in trees.items():
        for skill in sorted(p for p in tree.iterdir() if p.is_dir()):
            md = skill / "SKILL.md"
            fm = frontmatter(md.read_text(encoding="utf-8")) if md.is_file() else {}
            where = f"{mirror}/{skill.name}"
            if not md.is_file():
                found.append(("FAIL", f"{where}: falta SKILL.md"))
            elif fm.get("name") != skill.name or not SKILL_NAME.match(skill.name) or len(skill.name) > 64:
                found.append(("FAIL", f"{where}/SKILL.md: 'name' deve ser igual à pasta (a-z, 0-9, hífen; até 64)"))
            elif not 1 <= len(fm.get("description", "")) <= 1024:
                found.append(("FAIL", f"{where}/SKILL.md: 'description' de 1 a 1024 caracteres é obrigatória"))
    if len(trees) == 1 and ".agents/skills" in trees:
        found.append(("WARN", ".claude/skills/: ausente; o Claude Code só enxerga skills lá (copie .agents/skills/)"))
    if len(trees) == 2:
        a, c = trees[".agents/skills"], trees[".claude/skills"]
        files = lambda t: {p.relative_to(t).as_posix() for p in t.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
        for rel in sorted(files(a) | files(c)):
            pa, pc = a / rel, c / rel
            if not (pa.is_file() and pc.is_file() and pa.read_bytes() == pc.read_bytes()):
                found.append(("FAIL", f"skills divergentes: .agents/skills/{rel} ≠ .claude/skills/{rel} (a fonte é .agents/skills/)"))
    return found


def git(root: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None


def last_commit_date(root: Path) -> str | None:
    """Data do último commit, só quando a pasta é a raiz do repositório (exemplos em subpasta não contam)."""
    top = git(root, "rev-parse", "--show-toplevel")
    if not top or Path(top).resolve() != root.resolve():
        return None
    return git(root, "log", "-1", "--format=%cs")


def check(root: Path, template: bool = False) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    present = []
    for names in CORE:
        hit = next((n for n in names if (root / n).is_file()), None)
        if hit:
            present.append(hit)
        else:
            found.append(("FAIL", f"{' ou '.join(names)}: arquivo obrigatório ausente"))
    present += [n for n in OPTIONAL if (root / n).is_file()]
    if not template:
        for name in present:
            n = sum(1 for line in (root / name).read_text(encoding="utf-8").splitlines() if PLACEHOLDER.search(line))
            if n:
                found.append(("FAIL", f"{name}: {n} linha(s) com {{{{placeholder}}}} não preenchido"))
    state = root / "STATE.md"
    if state.is_file():
        text = state.read_text(encoding="utf-8")
        m = NEXT_ACTION.search(text)
        rest = text[m.end():].split("\n#", 1)[0] if m else ""
        if not m or not any(l.strip().lstrip("-* ").strip() for l in rest.splitlines()[1:]):
            found.append(("FAIL", "STATE.md: falta a seção 'Próxima ação' preenchida"))
        updated = UPDATED.search(text)
        committed = None if template else last_commit_date(root)
        if updated and committed and updated.group(1) < committed:
            found.append(("WARN", f"STATE.md: atualizado em {updated.group(1)}, último commit em {committed}; confira se ainda é o estado atual"))
    agents = root / "AGENTS.md"
    if agents.is_file() and len(agents.read_text(encoding="utf-8").splitlines()) > AGENTS_MAX_LINES:
        found.append(("WARN", f"AGENTS.md: mais de {AGENTS_MAX_LINES} linhas; mova procedimentos para skills"))
    claude = root / "CLAUDE.md"
    if claude.is_file():
        lines = [l.strip() for l in claude.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("<!--")]
        if "@AGENTS.md" not in lines:
            found.append(("WARN", "CLAUDE.md: deveria só importar @AGENTS.md, sem duplicar regras"))
        elif len(lines) > 1:
            found.append(("WARN", "CLAUDE.md: além de @AGENTS.md há regras próprias; mova-as para AGENTS.md"))
    gitignore = root / ".gitignore"
    if not gitignore.is_file() or ".env" not in gitignore.read_text(encoding="utf-8"):
        found.append(("WARN", ".gitignore: não ignora .env (risco de versionar segredo)"))
    config = root / ".agents" / "ideias.json"
    if config.is_file():
        try:
            data = json.loads(config.read_text(encoding="utf-8"))
        except ValueError as err:
            found.append(("FAIL", f".agents/ideias.json: JSON inválido ({err})"))
        else:
            if not template and not str(data.get("verify", "")).strip():
                found.append(("WARN", ".agents/ideias.json: 'verify' vazio; o hook de fim não roda a verificação"))
    found += check_skills(root)
    found += [("FAIL", f"link quebrado: {b}") for b in broken_links(root)]
    return found


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    root = Path(args[0])
    if not root.is_dir():
        print(f"erro: pasta não encontrada: {root}", file=sys.stderr)
        return 2
    found = check(root, template="--template" in argv)
    fails = sum(1 for level, _ in found if level == "FAIL")
    warns = len(found) - fails
    code = 1 if fails or (warns and "--strict" in argv) else 0
    if "--json" in argv:
        print(json.dumps({"result": "FAIL" if code else "PASS", "root": str(root), "fails": fails, "warns": warns,
                          "findings": [{"level": l, "message": m} for l, m in found]}, ensure_ascii=False, indent=2))
        return code
    for level, msg in found:
        print(f"{level} {msg}")
    print(f"{'FAIL' if fails else 'PASS'} {root}: {fails} falha(s), {warns} aviso(s)")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
