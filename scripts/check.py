#!/usr/bin/env python3
"""Confere se um projeto segue o kit do Ideias Standard (somente leitura).

Uso: python check.py <projeto> [--template] [--strict] [--json]
Saída: 0 OK, 1 falhou (ou aviso com --strict), 2 erro de uso.
Não substitui testes, lint ou build do projeto.
"""

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

# Cada item aceita nomes alternativos: projetos podem divergir (ex.: PRODUCT.md exigido por ferramenta de design).
CORE = [
    ("README.md",),
    ("AGENTS.md",),
    ("PROJECT.md", "PRODUCT.md"),
    ("ROADMAP.md",),
    ("STATE.md",),
]
OPTIONAL = ["DESIGN.md"]  # conferido só se existir (projeto sem interface não tem)
PLACEHOLDER = re.compile(r"(?<!\$)\{\{[^{}\n]*\}\}")
TEMPLATE_CODE_PLACEHOLDERS = frozenset(
    {
        "{{instalar}}",
        "{{rodar}}",
        "{{lint + tipos + testes + build}}",
        "{{comando}}",
    }
)
IGNORE_PLACEHOLDER = re.compile(r"<!--\s*ideias:ignore-placeholder\s*-->")
IGNORE_LINK = re.compile(r"<!--\s*ideias:ignore-link\s*-->")
FENCE_OPEN = re.compile(r"^(`{3,}|~{3,})(.*)$")
NEXT_ACTION = re.compile(
    r"^#+\s*(pr[oó]xima a[cç][aã]o|next action)", re.IGNORECASE | re.MULTILINE
)
UPDATED = re.compile(r"\*\*Atualizado:\*\*\s*(\d{4}-\d{2}-\d{2})")
LINK = re.compile(r"(?<!!)\[[^\]\n]*\]\(([^)\s]+)\)")
AGENTS_MAX_LINES = (
    120  # contexto permanente demais reduz acerto e encarece (docs/PESQUISA.md)
)
SKIP_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "dist",
    "build",
    "__pycache__",
    "arquivo",
}
SKILL_NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SKILL_MIRRORS = (".agents/skills", ".claude/skills")  # Codex/Antigravity e Claude Code
HOOK_CONFIGS = (".claude/settings.json", ".codex/hooks.json", ".agents/hooks.json")
GEMINI_CONFIG = ".gemini/settings.json"
GUARD_DEST = ".agents/ideias/guard.py"


def read_utf8(
    path: Path,
    root: Path,
    found: list[tuple[str, str]] | None = None,
    seen_errors: set[str] | None = None,
) -> str | None:
    rel = path.relative_to(root).as_posix()
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        msg = f"{rel}: arquivo não está em UTF-8; converta para UTF-8 e tente novamente"
    except OSError as err:
        detail = err.strerror or str(err)
        msg = f"{rel}: erro ao ler arquivo ({detail}); verifique permissões e se o arquivo está acessível"
    if found is not None and (seen_errors is None or rel not in seen_errors):
        found.append(("FAIL", msg))
        if seen_errors is not None:
            seen_errors.add(rel)
    return None


def markdown_files(root: Path):
    paths = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        base = Path(dirpath)
        for name in filenames:
            if fnmatch.fnmatch(name, "*.md"):
                paths.append(base / name)
    yield from sorted(paths)


def _open_fence(stripped: str) -> tuple[str, int] | None:
    match = FENCE_OPEN.match(stripped)
    if not match:
        return None
    marker, info = match.group(1), match.group(2)
    if marker[0] == "`" and "`" in info:
        return None
    return marker[0], len(marker)


def _is_closing_fence(stripped: str, fence_char: str, fence_len: int) -> bool:
    if not stripped.startswith(fence_char * fence_len):
        return False
    rest = stripped.lstrip(fence_char)
    return not rest.strip()


def _split_inline_code(line: str) -> list[tuple[bool, str]]:
    """Divide uma linha Markdown em segmentos (is_code, text), respeitando crases simples e múltiplas."""
    segments: list[tuple[bool, str]] = []
    prose_start = 0
    i = 0
    n = len(line)
    while i < n:
        if line[i] == "\\" and i + 1 < n and line[i + 1] == "`":
            i += 2
            continue
        if line[i] != "`":
            i += 1
            continue
        run_end = i
        while run_end < n and line[run_end] == "`":
            run_end += 1
        tick_len = run_end - i
        search = run_end
        close_start = -1
        while search < n:
            pos = line.find("`", search)
            if pos == -1:
                break
            end = pos
            while end < n and line[end] == "`":
                end += 1
            if end - pos == tick_len:
                close_start = pos
                break
            search = end
        if close_start != -1:
            if prose_start < i:
                segments.append((False, line[prose_start:i]))
            segments.append((True, line[run_end:close_start]))
            i = close_start + tick_len
            prose_start = i
        else:
            i = run_end
    if prose_start < n:
        segments.append((False, line[prose_start:]))
    return segments


def _has_template_code_placeholder(text: str) -> bool:
    return any(
        match.group(0) in TEMPLATE_CODE_PLACEHOLDERS
        for match in PLACEHOLDER.finditer(text)
    )


def _is_standalone_directive(line: str, pattern: re.Pattern[str]) -> bool:
    return bool(pattern.fullmatch(line.strip()))


def placeholder_lines(text: str) -> list[int]:
    """Retorna números de linha (1-based) com placeholders não preenchidos, respeitando Markdown e diretivas."""
    hits: list[int] = []
    fence_char = ""
    fence_len = 0
    ignore_next = False

    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip(" ")
        indent = len(line) - len(stripped)

        if fence_char:
            if indent <= 3 and _is_closing_fence(stripped, fence_char, fence_len):
                fence_char = ""
                fence_len = 0
                continue
            if (
                not ignore_next
                and not IGNORE_PLACEHOLDER.search(line)
                and _has_template_code_placeholder(line)
            ):
                hits.append(idx)
            ignore_next = False
            continue

        opened = _open_fence(stripped) if indent <= 3 else None
        if opened is not None:
            fence_char, fence_len = opened
            continue

        if _is_standalone_directive(line, IGNORE_PLACEHOLDER):
            ignore_next = True
            continue
        if _is_standalone_directive(line, IGNORE_LINK):
            continue

        if ignore_next:
            ignore_next = False
            continue

        segments = _split_inline_code(line)
        prose = "".join(seg for is_code, seg in segments if not is_code)
        if IGNORE_PLACEHOLDER.search(prose):
            continue

        if PLACEHOLDER.search(prose) or any(
            _has_template_code_placeholder(seg) for is_code, seg in segments if is_code
        ):
            hits.append(idx)

    return hits


def broken_links(
    root: Path,
    found: list[tuple[str, str]] | None = None,
    seen_errors: set[str] | None = None,
) -> list[str]:
    bad = []
    for md in markdown_files(root):
        raw = read_utf8(md, root, found, seen_errors)
        if raw is None:
            continue
        fence_char = ""
        fence_len = 0
        ignore_next = False
        for line in raw.splitlines():
            stripped = line.lstrip(" ")
            indent = len(line) - len(stripped)
            if fence_char:
                if indent <= 3 and _is_closing_fence(stripped, fence_char, fence_len):
                    fence_char = ""
                    fence_len = 0
                continue
            opened = _open_fence(stripped) if indent <= 3 else None
            if opened is not None:
                fence_char, fence_len = opened
                continue
            if _is_standalone_directive(line, IGNORE_LINK):
                ignore_next = True
                continue
            if _is_standalone_directive(line, IGNORE_PLACEHOLDER):
                continue
            if ignore_next:
                ignore_next = False
                continue
            prose = "".join(
                seg for is_code, seg in _split_inline_code(line) if not is_code
            )
            if IGNORE_LINK.search(prose):
                continue
            for target in LINK.findall(prose):
                if (
                    re.match(r"^[a-z][a-z0-9+.-]*:", target, re.IGNORECASE)
                    or target.startswith(("#", "?"))
                    or "{{" in target
                ):
                    continue
                path = unquote(target.split("#", 1)[0].split("?", 1)[0])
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


def check_skills(
    root: Path, seen_errors: set[str] | None = None
) -> list[tuple[str, str]]:
    found = []
    trees = {m: root / m for m in SKILL_MIRRORS if (root / m).is_dir()}
    for mirror, tree in trees.items():
        for skill in sorted(p for p in tree.iterdir() if p.is_dir()):
            md = skill / "SKILL.md"
            where = f"{mirror}/{skill.name}"
            if not md.is_file():
                found.append(("FAIL", f"{where}: falta SKILL.md"))
                continue
            raw = read_utf8(md, root, found, seen_errors)
            if raw is None:
                continue
            fm = frontmatter(raw)
            if (
                fm.get("name") != skill.name
                or not SKILL_NAME.match(skill.name)
                or len(skill.name) > 64
            ):
                found.append(
                    (
                        "FAIL",
                        f"{where}/SKILL.md: 'name' deve ser igual à pasta (a-z, 0-9, hífen; até 64)",
                    )
                )
            elif not 1 <= len(fm.get("description", "")) <= 1024:
                found.append(
                    (
                        "FAIL",
                        f"{where}/SKILL.md: 'description' de 1 a 1024 caracteres é obrigatória",
                    )
                )
    if len(trees) == 1 and ".agents/skills" in trees:
        found.append(
            (
                "WARN",
                ".claude/skills/: ausente; o Claude Code só enxerga skills lá (copie .agents/skills/)",
            )
        )
    if len(trees) == 2:
        a, c = trees[".agents/skills"], trees[".claude/skills"]

        def files(t: Path) -> set[str]:
            return {
                p.relative_to(t).as_posix()
                for p in t.rglob("*")
                if p.is_file() and "__pycache__" not in p.parts
            }

        for rel in sorted(files(a) | files(c)):
            pa, pc = a / rel, c / rel
            if not (pa.is_file() and pc.is_file()):
                found.append(
                    (
                        "FAIL",
                        f"skills divergentes: .agents/skills/{rel} ≠ .claude/skills/{rel} (a fonte é .agents/skills/)",
                    )
                )
                continue
            try:
                same = pa.read_bytes() == pc.read_bytes()
            except OSError as err:
                detail = err.strerror or str(err)
                found.append(
                    (
                        "FAIL",
                        f".agents/skills/{rel}: erro ao comparar espelho de skills ({detail}); verifique permissões",
                    )
                )
                continue
            if not same:
                found.append(
                    (
                        "FAIL",
                        f"skills divergentes: .agents/skills/{rel} ≠ .claude/skills/{rel} (a fonte é .agents/skills/)",
                    )
                )
    return found


def git(root: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None


def last_commit_date(root: Path) -> str | None:
    """Data do último commit, só quando a pasta é a raiz do repositório (exemplos em subpasta não contam)."""
    top = git(root, "rev-parse", "--show-toplevel")
    if not top or Path(top).resolve() != root.resolve():
        return None
    return git(root, "log", "-1", "--format=%cs")


def _entries_invoke_guard(entries: object) -> bool:
    if not isinstance(entries, list):
        return False
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        cmd = entry.get("command")
        if isinstance(cmd, str) and GUARD_DEST in cmd.replace("\\", "/"):
            return True
        nested = entry.get("hooks")
        if isinstance(nested, list):
            for sub in nested:
                if not isinstance(sub, dict):
                    continue
                sub_cmd = sub.get("command")
                if isinstance(sub_cmd, str) and GUARD_DEST in sub_cmd.replace(
                    "\\", "/"
                ):
                    return True
    return False


def _hook_wiring(rel: str, data: dict) -> tuple[bool, bool]:
    if rel == ".agents/hooks.json":
        has_pre = any(
            isinstance(group, dict) and _entries_invoke_guard(group.get("PreToolUse"))
            for group in data.values()
        )
        has_stop = any(
            isinstance(group, dict) and _entries_invoke_guard(group.get("Stop"))
            for group in data.values()
        )
        return has_pre, has_stop
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return False, False
    return (
        _entries_invoke_guard(hooks.get("PreToolUse")),
        _entries_invoke_guard(hooks.get("Stop")),
    )


def check_agent_configs(
    root: Path,
    found: list[tuple[str, str]],
    seen_errors: set[str] | None = None,
) -> bool:
    """Valida configs JSON de hooks e Gemini presentes. Retorna True se houver hook Stop ligado ao guard.py."""
    has_wired_stop = False
    for rel in HOOK_CONFIGS:
        path = root / rel
        if not path.is_file():
            continue
        raw = read_utf8(path, root, found, seen_errors)
        if raw is None:
            continue
        try:
            data = json.loads(raw)
        except ValueError as err:
            found.append(("FAIL", f"{rel}: JSON inválido ({err})"))
            continue
        if not isinstance(data, dict):
            found.append(("FAIL", f"{rel}: JSON deve ser um objeto ({{...}})"))
            continue
        has_pre, has_stop = _hook_wiring(rel, data)
        if has_stop:
            has_wired_stop = True
        missing = []
        if not has_pre:
            missing.append("PreToolUse")
        if not has_stop:
            missing.append("Stop")
        if missing:
            found.append(
                (
                    "WARN",
                    f"{rel}: hook(s) {' e '.join(missing)} sem '{GUARD_DEST}'; execute init.py --force ou configure manualmente",
                )
            )

    gemini_path = root / GEMINI_CONFIG
    if gemini_path.is_file():
        raw = read_utf8(gemini_path, root, found, seen_errors)
        if raw is not None:
            try:
                data = json.loads(raw)
            except ValueError as err:
                found.append(("FAIL", f"{GEMINI_CONFIG}: JSON inválido ({err})"))
            else:
                if not isinstance(data, dict):
                    found.append(
                        ("FAIL", f"{GEMINI_CONFIG}: JSON deve ser um objeto ({{...}})")
                    )
                else:
                    ctx = data.get("context")
                    file_name = ctx.get("fileName") if isinstance(ctx, dict) else None
                    has_agents = file_name == "AGENTS.md" or (
                        isinstance(file_name, list) and "AGENTS.md" in file_name
                    )
                    if not has_agents:
                        found.append(
                            (
                                "WARN",
                                f"{GEMINI_CONFIG}: 'context.fileName' não inclui 'AGENTS.md'; adicione 'AGENTS.md' ou execute init.py --force",
                            )
                        )
    return has_wired_stop


def check(root: Path, template: bool = False) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    seen_errors: set[str] = set()
    present = []
    for names in CORE:
        matched = [n for n in names if (root / n).is_file()]
        if matched:
            present.append(matched[0])
            if len(matched) > 1:
                found.append(
                    (
                        "WARN",
                        f"{' e '.join(matched)}: ambos existem; mantenha apenas um documento de visão para evitar ambiguidade",
                    )
                )
        else:
            found.append(("FAIL", f"{' ou '.join(names)}: arquivo obrigatório ausente"))
    present += [n for n in OPTIONAL if (root / n).is_file()]
    if not template:
        for name in present:
            text = read_utf8(root / name, root, found, seen_errors)
            if text is None:
                continue
            hits = placeholder_lines(text)
            if hits:
                label = "linha" if len(hits) == 1 else "linhas"
                line_list = ", ".join(str(idx) for idx in hits)
                found.append(
                    (
                        "FAIL",
                        f"{name}: {len(hits)} linha(s) com {{{{placeholder}}}} não preenchido ({label}: {line_list})",
                    )
                )
    state = root / "STATE.md"
    if state.is_file():
        text = read_utf8(state, root, found, seen_errors)
        if text is not None:
            m = NEXT_ACTION.search(text)
            rest = text[m.end() :].split("\n#", 1)[0] if m else ""
            if not m or not any(
                line.strip().lstrip("-* ").strip() for line in rest.splitlines()[1:]
            ):
                found.append(
                    ("FAIL", "STATE.md: falta a seção 'Próxima ação' preenchida")
                )
            updated = UPDATED.search(text)
            committed = None if template else last_commit_date(root)
            if updated and committed and updated.group(1) < committed:
                found.append(
                    (
                        "WARN",
                        f"STATE.md: atualizado em {updated.group(1)}, último commit em {committed}; confira se ainda é o estado atual",
                    )
                )
    agents = root / "AGENTS.md"
    if agents.is_file():
        text = read_utf8(agents, root, found, seen_errors)
        if text is not None and len(text.splitlines()) > AGENTS_MAX_LINES:
            found.append(
                (
                    "WARN",
                    f"AGENTS.md: mais de {AGENTS_MAX_LINES} linhas; mova procedimentos para skills",
                )
            )
    claude = root / "CLAUDE.md"
    if claude.is_file():
        text = read_utf8(claude, root, found, seen_errors)
        if text is not None:
            lines = [
                line.strip()
                for line in text.splitlines()
                if line.strip() and not line.startswith("<!--")
            ]
            if "@AGENTS.md" not in lines:
                found.append(
                    (
                        "WARN",
                        "CLAUDE.md: deveria só importar @AGENTS.md, sem duplicar regras",
                    )
                )
            elif len(lines) > 1:
                found.append(
                    (
                        "WARN",
                        "CLAUDE.md: além de @AGENTS.md há regras próprias; mova-as para AGENTS.md",
                    )
                )
    gitignore = root / ".gitignore"
    if not gitignore.is_file():
        found.append(
            ("WARN", ".gitignore: não ignora .env (risco de versionar segredo)")
        )
    else:
        text = read_utf8(gitignore, root, found, seen_errors)
        if text is not None and ".env" not in text:
            found.append(
                ("WARN", ".gitignore: não ignora .env (risco de versionar segredo)")
            )
    has_wired_stop = check_agent_configs(root, found, seen_errors)
    config = root / ".agents" / "ideias.json"
    if config.is_file():
        raw = read_utf8(config, root, found, seen_errors)
        if raw is not None:
            try:
                data = json.loads(raw)
            except ValueError as err:
                found.append(("FAIL", f".agents/ideias.json: JSON inválido ({err})"))
            else:
                if not isinstance(data, dict):
                    found.append(
                        ("FAIL", ".agents/ideias.json: JSON deve ser um objeto ({...})")
                    )
                else:
                    verify = data.get("verify", "")
                    if not isinstance(verify, str):
                        found.append(
                            (
                                "FAIL",
                                '.agents/ideias.json: campo "verify" deve ser uma string',
                            )
                        )
                    elif not template and not verify.strip():
                        if has_wired_stop:
                            found.append(
                                (
                                    "WARN",
                                    ".agents/ideias.json: 'verify' vazio; o hook de fim não roda a verificação",
                                )
                            )
                        else:
                            found.append(
                                (
                                    "WARN",
                                    ".agents/ideias.json: 'verify' vazio; `python .agents/ideias/guard.py verify` não tem comando configurado",
                                )
                            )
    found += check_skills(root, seen_errors)
    found += [
        ("FAIL", f"link quebrado: {b}") for b in broken_links(root, found, seen_errors)
    ]
    return found


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description="Confere se um projeto segue o kit do Ideias Standard (somente leitura).",
        prog="check.py",
        allow_abbrev=False,
    )
    parser.add_argument(
        "projeto", type=Path, help="Caminho da pasta do projeto a verificar"
    )
    parser.add_argument(
        "--template",
        action="store_true",
        help="Permite placeholders e verify vazio (modo template)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Reprova também quando houver avisos (WARN)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Emite resultado estruturado em JSON",
    )
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code != 0 else 0
    root = args.projeto
    if not root.is_dir():
        print(f"erro: pasta não encontrada: {root}", file=sys.stderr)
        return 2
    found = check(root, template=args.template)
    fails = sum(1 for level, _ in found if level == "FAIL")
    warns = len(found) - fails
    code = 1 if fails or (warns and args.strict) else 0
    if args.json_output:
        print(
            json.dumps(
                {
                    "result": "FAIL" if code else "PASS",
                    "root": str(root),
                    "fails": fails,
                    "warns": warns,
                    "findings": [
                        {"level": level, "message": msg} for level, msg in found
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return code
    for level, msg in found:
        print(f"{level} {msg}")
    print(f"{'FAIL' if code else 'PASS'} {root}: {fails} falha(s), {warns} aviso(s)")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
