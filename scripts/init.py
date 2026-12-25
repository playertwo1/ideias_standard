#!/usr/bin/env python3
"""Inicializa (ou atualiza) um projeto com o template do Ideias Standard.

Uso:
  python scripts/init.py <destino> [--name "Nome do Projeto"] [--minimal] [--with-design] [--force] [--verbose]

Execução remota direta (sem clonar; baixa a versão fixa do kit, não a main):
  curl -sSL https://raw.githubusercontent.com/playertwo1/ideias_standard/v1.6.0/scripts/init.py | python3 - meu-projeto
  irm https://raw.githubusercontent.com/playertwo1/ideias_standard/v1.6.0/scripts/init.py | python - meu-projeto
"""

import argparse
import io
import json
import os
import re
import shlex
import sys
import zipfile
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

KIT_VERSION = "1.6.0"  # igual ao arquivo VERSION (conferido nos testes)
REPO_ZIP_URL = f"https://github.com/playertwo1/ideias_standard/archive/refs/tags/v{KIT_VERSION}.zip"
CHECKER_DEST = ".agents/ideias/check.py"
GUARD_DEST = ".agents/ideias/guard.py"
KIT_MANAGED = {CHECKER_DEST, GUARD_DEST}
CONFIG = ".agents/ideias.json"
# --minimal: documentos obrigatórios, pontes de contexto, checker e o executor do verify (sem skills nem hooks).
MINIMAL = {
    "README.md",
    "AGENTS.md",
    "CLAUDE.md",
    "PROJECT.md",
    "ROADMAP.md",
    "STATE.md",
    ".gitignore",
    ".editorconfig",
    ".gemini/settings.json",
    CHECKER_DEST,
    CONFIG,
    GUARD_DEST,
}
HOOK_CONFIGS = {".claude/settings.json", ".codex/hooks.json", ".agents/hooks.json"}
GEMINI_CONFIG = ".gemini/settings.json"
MERGEABLE_CONFIGS = HOOK_CONFIGS | {GEMINI_CONFIG}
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
DOC_ALIASES: dict[str, tuple[str, ...]] = {
    "PROJECT.md": ("PRODUCT.md",),
}
CHECKED_DOCS = (
    "PROJECT.md",
    "PRODUCT.md",
    "AGENTS.md",
    "STATE.md",
    "ROADMAP.md",
    "README.md",
    "DESIGN.md",
)


def find_local_repo() -> Path | None:
    try:
        if "__file__" in globals() and __file__ and not __file__.startswith("<"):
            p = Path(__file__).resolve().parent.parent
            if (p / "template").is_dir() and (p / "scripts" / "check.py").is_file():
                return p
    except (OSError, RuntimeError, ValueError):
        return None
    return None


def wanted(rel: str) -> bool:
    return "__pycache__" not in rel and not rel.endswith((".pyc", ".pyo"))


def local_files(repo: Path):
    template = repo / "template"
    for path in sorted(template.rglob("*")):
        rel = path.relative_to(template).as_posix()
        if path.is_file() and wanted(rel):
            yield rel, path.read_bytes()
    yield CHECKER_DEST, (repo / "scripts" / "check.py").read_bytes()


def remote_files():
    req = Request(REPO_ZIP_URL, headers={"User-Agent": "ideias_standard-init"})
    with urlopen(req, timeout=60) as resp:
        data = resp.read()
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = zf.namelist()
        if not names:
            raise zipfile.BadZipFile("arquivo ZIP vazio")
        top = names[0].split("/", 1)[0] + "/"
        for member in names:
            if member.endswith("/") or not wanted(member):
                continue
            if member.startswith(top + "template/"):
                yield member[len(top + "template/") :], zf.read(member)
            elif member == top + "scripts/check.py":
                yield CHECKER_DEST, zf.read(member)


def existing_doc_alias(dest: Path, rel: str) -> str | None:
    for alias in DOC_ALIASES.get(rel, ()):
        if (dest / alias).exists():
            return alias
    return None


def adapt(
    rel: str,
    data: bytes,
    project_name: bytes,
    minimal: bool = False,
    vision_doc: str = "PROJECT.md",
) -> bytes:
    if rel.endswith(".md"):
        today = date.today().isoformat().encode("utf-8")
        data = data.replace(b"{{nome do projeto}}", project_name)
        data = data.replace(b"{{AAAA-MM-DD}}", today)
        if rel == "ROADMAP.md" and vision_doc != "PROJECT.md":
            data = data.replace(b"PROJECT.md", vision_doc.encode("utf-8"))
        if minimal:
            if rel == "AGENTS.md":
                data = data.replace(
                    "Comece por `STATE.md`. Procedimentos estão em skills, carregadas sob demanda: "
                    "`planejar-feature`, `cuidar-da-execucao`, `auditar`, `fechar-entrega`.".encode(),
                    b"Comece por `STATE.md`.",
                )
                data = data.replace(
                    "; o hook de fim o roda quando há mudança.".encode(),
                    b".",
                )
            elif rel == "ROADMAP.md":
                data = data.replace(
                    " · **Como fechar:** skill `fechar-entrega`".encode(),
                    b"",
                )
                data = data.replace(
                    "{{decisão em docs/DECISIONS.md}}".encode(),
                    "{{motivo/decisão}}".encode(),
                )
    if rel in HOOK_CONFIGS and os.name == "nt":
        data = data.replace(
            b'"python3 ', b'"python '
        )  # no Windows o interpretador é `python`
    return data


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


def pending_placeholder_files(dest: Path) -> list[str]:
    pending: list[str] = []
    for rel in CHECKED_DOCS:
        path = dest / rel
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if placeholder_lines(text):
            pending.append(rel)
    return pending


def format_file_list(files: list[str]) -> str:
    if len(files) <= 1:
        return files[0] if files else ""
    return ", ".join(files[:-1]) + f" e {files[-1]}"


def has_verify_command(dest: Path) -> bool:
    path = dest / CONFIG
    if not path.is_file():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False
    if not isinstance(data, dict):
        return False
    verify = data.get("verify")
    return isinstance(verify, str) and bool(verify.strip())


def format_check_command(dest: Path, cwd: Path | None = None) -> str:
    base = (cwd if cwd is not None else Path.cwd()).resolve()
    resolved_dest = dest.resolve() if dest.is_absolute() else (base / dest).resolve()
    if resolved_dest == base:
        return f"python {CHECKER_DEST} ."
    checker = shlex.quote((dest / CHECKER_DEST).as_posix())
    target = shlex.quote(dest.as_posix())
    return f"python {checker} {target}"


def _load_config(path: Path) -> dict:
    """Lê e valida .agents/ideias.json (UTF-8, sintaxe JSON e objeto na raiz)."""
    try:
        raw = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as err:
        raise ValueError(
            f"{CONFIG} não está em UTF-8 ({path}). Converta o arquivo para UTF-8 e execute novamente com --force."
        ) from err
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as err:
        raise ValueError(
            f"{CONFIG} contém JSON inválido ({err.msg}, linha {err.lineno}, coluna {err.colno}). "
            f"Corrija a sintaxe em {path} e execute novamente com --force."
        ) from err
    if not isinstance(data, dict):
        raise ValueError(  # noqa: TRY004
            f"{CONFIG} deve conter um objeto JSON ({{...}}). Corrija {path} e execute novamente com --force."
        )
    return data


def stamp_version(path: Path) -> bool:
    """Atualiza kit_version num .agents/ideias.json existente, preservando o resto (ex.: verify).

    Retorna True se o arquivo foi atualizado e False se já estava na versão atual.
    """
    data = _load_config(path)
    if data.get("kit_version") != KIT_VERSION:
        data["kit_version"] = KIT_VERSION
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return True
    return False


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


def _merge_hooks_container(
    existing: dict, template_hooks: dict, field_label: str
) -> bool:
    hooks = existing.get("hooks")
    if hooks is None:
        if "hooks" in existing:
            raise ValueError(f'campo "{field_label}" deve ser um objeto JSON')
        hooks = {}
        existing["hooks"] = hooks
    elif not isinstance(hooks, dict):
        raise ValueError(f'campo "{field_label}" deve ser um objeto JSON')

    changed = False
    for event_name in ("PreToolUse", "Stop"):
        tmpl_entries = template_hooks.get(event_name)
        if not isinstance(tmpl_entries, list):
            continue
        cur_entries = hooks.get(event_name)
        if cur_entries is None:
            if event_name in hooks:
                raise ValueError(
                    f'campo "{field_label}.{event_name}" deve ser uma lista'
                )
            hooks[event_name] = list(tmpl_entries)
            changed = True
            continue
        if not isinstance(cur_entries, list):
            raise TypeError(f'campo "{field_label}.{event_name}" deve ser uma lista')
        if not _entries_invoke_guard(cur_entries):
            cur_entries.extend(tmpl_entries)
            changed = True
    return changed


def _merge_claude_settings(existing: dict, template_data: dict) -> bool:
    changed = False
    tmpl_deny = template_data.get("permissions", {}).get("deny", [])
    perms = existing.get("permissions")
    if perms is None:
        if "permissions" in existing:
            raise ValueError('campo "permissions" deve ser um objeto JSON')
        perms = {}
        existing["permissions"] = perms
    elif not isinstance(perms, dict):
        raise ValueError('campo "permissions" deve ser um objeto JSON')

    deny = perms.get("deny")
    if deny is None:
        if "deny" in perms:
            raise ValueError('campo "permissions.deny" deve ser uma lista')
        deny = []
        perms["deny"] = deny
    elif not isinstance(deny, list):
        raise ValueError('campo "permissions.deny" deve ser uma lista')

    for rule in tmpl_deny:
        if rule not in deny:
            deny.append(rule)
            changed = True

    if _merge_hooks_container(existing, template_data.get("hooks", {}), "hooks"):
        changed = True
    return changed


def _merge_codex_hooks(existing: dict, template_data: dict) -> bool:
    return _merge_hooks_container(existing, template_data.get("hooks", {}), "hooks")


def _merge_antigravity_hooks(existing: dict, template_data: dict) -> bool:
    tmpl_group = template_data.get("ideias-guard", {})
    changed = False
    for event_name in ("PreToolUse", "Stop"):
        tmpl_entries = tmpl_group.get(event_name)
        if not isinstance(tmpl_entries, list):
            continue
        already_wired = any(
            isinstance(group, dict) and _entries_invoke_guard(group.get(event_name))
            for group in existing.values()
        )
        if already_wired:
            continue
        group = existing.get("ideias-guard")
        if group is None:
            if "ideias-guard" in existing:
                raise ValueError('campo "ideias-guard" deve ser um objeto JSON')
            group = {}
            existing["ideias-guard"] = group
        elif not isinstance(group, dict):
            raise ValueError('campo "ideias-guard" deve ser um objeto JSON')
        cur_entries = group.get(event_name)
        if cur_entries is None:
            if event_name in group:
                raise ValueError(
                    f'campo "ideias-guard.{event_name}" deve ser uma lista'
                )
            group[event_name] = list(tmpl_entries)
            changed = True
        elif not isinstance(cur_entries, list):
            raise ValueError(f'campo "ideias-guard.{event_name}" deve ser uma lista')
        else:
            cur_entries.extend(tmpl_entries)
            changed = True
    return changed


def _merge_gemini_settings(existing: dict, template_data: dict) -> bool:
    del template_data
    ctx = existing.get("context")
    if ctx is None:
        if "context" in existing:
            raise ValueError('campo "context" deve ser um objeto JSON')
        existing["context"] = {"fileName": ["AGENTS.md"]}
        return True
    if not isinstance(ctx, dict):
        raise TypeError('campo "context" deve ser um objeto JSON')

    file_name = ctx.get("fileName")
    if file_name is None:
        if "fileName" in ctx:
            raise ValueError('campo "context.fileName" deve ser string ou lista')
        ctx["fileName"] = ["AGENTS.md"]
        return True
    if isinstance(file_name, str):
        if file_name == "AGENTS.md":
            return False
        ctx["fileName"] = (
            [file_name, "AGENTS.md"] if file_name.strip() else ["AGENTS.md"]
        )
        return True
    if isinstance(file_name, list):
        if not all(isinstance(item, str) for item in file_name):
            raise ValueError('campo "context.fileName" deve conter apenas strings')
        if "AGENTS.md" in file_name:
            return False
        file_name.append("AGENTS.md")
        return True
    raise ValueError('campo "context.fileName" deve ser string ou lista')


def merge_agent_config(
    rel: str, target: Path, template_bytes: bytes
) -> tuple[str, str | None]:
    """Mescla entradas do kit num config JSON de agente existente sem sobrescrever chaves do usuário.

    Retorna ("merged", None), ("kept", None) ou ("failed", motivo).
    """
    try:
        raw = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return "failed", "arquivo não está em UTF-8"
    except OSError as err:
        return "failed", err.strerror or str(err)
    try:
        existing = json.loads(raw)
    except json.JSONDecodeError as err:
        return (
            "failed",
            f"JSON inválido ({err.msg}, linha {err.lineno}, coluna {err.colno})",
        )
    if not isinstance(existing, dict):
        return "failed", "JSON deve ser um objeto ({...})"

    template_data = json.loads(template_bytes.decode("utf-8"))
    mergers = {
        ".claude/settings.json": _merge_claude_settings,
        ".codex/hooks.json": _merge_codex_hooks,
        ".agents/hooks.json": _merge_antigravity_hooks,
        GEMINI_CONFIG: _merge_gemini_settings,
    }
    try:
        changed = mergers[rel](existing, template_data)
    except (TypeError, ValueError) as err:
        return "failed", str(err)

    if not changed:
        return "kept", None
    target.write_text(
        json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return "merged", None


def init_project(
    dest: Path,
    name: str | None = None,
    no_design: bool = False,
    force: bool = False,
    minimal: bool = False,
    updated: list[str] | None = None,
    with_design: bool = False,
    merged: list[str] | None = None,
    merge_warnings: list[tuple[str, str]] | None = None,
    created: list[str] | None = None,
) -> list[str]:
    """Cria os arquivos do template em dest. Nunca sobrescreve arquivos do projeto: devolve os que foram mantidos."""
    if dest.exists() and not dest.is_dir():
        raise ValueError(
            f"destino existe e não é uma pasta: {dest}. Informe um caminho de pasta válido."
        )
    if dest.exists() and any(dest.iterdir()) and not force:
        raise ValueError(
            f"pasta de destino não está vazia: {dest}. Use --force para adicionar só os arquivos que faltam."
        )

    config_path = dest / CONFIG
    if config_path.exists():
        _load_config(config_path)

    dest.mkdir(parents=True, exist_ok=True)
    project_name = (name or dest.resolve().name).encode("utf-8")
    include_design = with_design and not no_design
    vision_doc = (
        existing_doc_alias(dest, "PROJECT.md") or "PROJECT.md"
        if not (dest / "PROJECT.md").exists()
        else "PROJECT.md"
    )
    repo = find_local_repo()
    kept = []
    for rel, data in local_files(repo) if repo else remote_files():
        if (rel == "DESIGN.md" and not include_design) or (
            minimal and rel not in MINIMAL
        ):
            continue
        target = dest / rel
        if target.exists():
            if rel == CONFIG:
                if stamp_version(target):
                    if updated is not None:
                        updated.append(rel)
                    continue
            elif rel in KIT_MANAGED:
                if target.read_bytes() != data:
                    target.write_bytes(data)
                    if updated is not None:
                        updated.append(rel)
                    continue
            elif rel in MERGEABLE_CONFIGS:
                adapted = adapt(
                    rel, data, project_name, minimal=minimal, vision_doc=vision_doc
                )
                status, reason = merge_agent_config(rel, target, adapted)
                if status == "merged":
                    if merged is not None:
                        merged.append(rel)
                    continue
                if status == "failed" and merge_warnings is not None and reason:
                    merge_warnings.append((rel, reason))
            kept.append(rel)
            continue
        alias = existing_doc_alias(dest, rel)
        if alias is not None:
            kept.append(alias)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(
            adapt(rel, data, project_name, minimal=minimal, vision_doc=vision_doc)
        )
        if created is not None:
            created.append(rel)
    return kept


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        description="Inicializa (ou atualiza com --force) um projeto com o template do Ideias Standard.",
        prog="init.py",
        allow_abbrev=False,
    )
    parser.add_argument("dest", type=Path, help="Caminho da pasta do projeto")
    parser.add_argument(
        "--name", type=str, default=None, help="Nome do projeto (padrão: nome da pasta)"
    )
    parser.add_argument(
        "--minimal",
        action="store_true",
        help="Só documentos obrigatórios, pontes, checker, .agents/ideias/guard.py e .agents/ideias.json (sem skills nem hooks)",
    )
    parser.add_argument(
        "--with-design",
        action="store_true",
        help="Incluir DESIGN.md (projetos com interface)",
    )
    parser.add_argument(
        "--no-design",
        action="store_true",
        help="Compatibilidade: não incluir DESIGN.md (já é o padrão)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Permite destino não vazio; mantém arquivos do projeto e atualiza check.py, guard.py e kit_version",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Lista também cada arquivo mantido inalterado no relatório final",
    )

    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code != 0 else 0

    created: list[str] = []
    updated: list[str] = []
    merged: list[str] = []
    merge_warnings: list[tuple[str, str]] = []
    try:
        kept = init_project(
            args.dest,
            name=args.name,
            no_design=args.no_design,
            force=args.force,
            minimal=args.minimal,
            updated=updated,
            with_design=args.with_design,
            merged=merged,
            merge_warnings=merge_warnings,
            created=created,
        )
    except (URLError, TimeoutError) as err:
        if isinstance(err, HTTPError):
            detail = f"HTTP {err.code} ({err.reason})"
        elif isinstance(err, URLError):
            detail = str(err.reason)
        else:
            detail = str(err)
        print(
            f"erro de rede ao baixar o kit ({REPO_ZIP_URL}): {detail}.\n"
            "Próximo passo: verifique sua conexão com a internet/proxy e tente novamente, "
            "ou clone o repositório e execute `python scripts/init.py` localmente.",
            file=sys.stderr,
        )
        return 1
    except zipfile.BadZipFile as err:
        print(
            f"erro: o arquivo ZIP do kit baixado está corrompido ou inválido ({err}).\n"
            "Próximo passo: tente executar novamente; se persistir, clone o repositório "
            "e execute `python scripts/init.py` localmente.",
            file=sys.stderr,
        )
        return 1
    except OSError as err:
        where = f" ({err.filename})" if err.filename else ""
        detail = err.strerror or str(err)
        print(
            f"erro de sistema de arquivos{where}: {detail}.\n"
            "Próximo passo: verifique permissões de leitura/escrita, espaço em disco e se o caminho está acessível.",
            file=sys.stderr,
        )
        return 1
    except ValueError as err:
        print(f"erro: {err}", file=sys.stderr)
        return 1

    print(f"PASS: projeto inicializado em {args.dest.resolve()} (kit {KIT_VERSION})")
    for rel in sorted(created):
        print(f"criado: {rel}")
    for rel in sorted(updated):
        print(f"atualizado (kit): {rel}")
    for rel in sorted(merged):
        print(f"mesclado (config): {rel}")
    for rel, reason in merge_warnings:
        print(
            f"aviso: {rel} não pôde ser mesclado automaticamente ({reason}); arquivo mantido intacto"
        )
    if kept:
        if args.verbose:
            for rel in sorted(kept):
                print(f"mantido (já existia): {rel}")
        else:
            unit = "arquivo inalterado" if len(kept) == 1 else "arquivos inalterados"
            print(
                f"mantido (já existia): {len(kept)} {unit} (use --verbose para listar)"
            )
    pending = pending_placeholder_files(args.dest)
    check_cmd = format_check_command(args.dest)
    steps: list[str] = []
    if pending:
        steps.append(f"preencha {format_file_list(pending)}")
    if not has_verify_command(args.dest):
        steps.append(f'defina "verify" em {CONFIG}')
    if merge_warnings:
        failed_files = [rel for rel, _ in merge_warnings]
        steps.append(f"mescle manualmente {format_file_list(failed_files)}")
    if steps:
        print(f"Próximo passo: {', '.join(steps)} e confira com: {check_cmd}")
    else:
        print(f"Próximo passo: confira com: {check_cmd}")
    if not args.minimal:
        print(
            "Codex: marque o projeto como confiável para valerem .codex/hooks.json e .codex/rules/."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
