#!/usr/bin/env python3
"""Guarda do Ideias Standard: um script para os hooks do Claude Code, do Codex e do Antigravity.

Uso:
  guard.py pre <claude|codex|antigravity>   hook antes de ferramenta (JSON no stdin)
  guard.py stop <claude|codex|antigravity>  hook de fim: roda o `verify` se há mudança no git
  guard.py verify                           roda o `verify` de .agents/ideias.json à mão

Bloqueia: leitura de .env* (exceto .env.example/.sample/.template), git push --force/-f,
git reset --hard e git clean -f. Só biblioteca padrão.
"""

import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / ".agents" / "ideias.json"
MAX_STOP_FAILURES = 3  # depois disso deixa encerrar, para não prender o agente num loop

ENV_NAME = re.compile(r"^\.env(\.(?!example$|sample$|template$)[\w.-]+)?$")
READER_COMMANDS = {
    ".",
    "cat",
    "type",
    "less",
    "more",
    "head",
    "tail",
    "bat",
    "nl",
    "grep",
    "rg",
    "sed",
    "awk",
    "source",
    "strings",
    "xxd",
    "od",
    "base64",
    "cp",
    "scp",
    "curl",
    "get-content",
    "gc",
    "select-string",
}
READERS = "(" + "|".join(sorted(READER_COMMANDS - {"."})) + ")"
FALLBACK_SEGMENT_SPLIT = re.compile(r"[|;&\n]")
FALLBACK_READER = re.compile(READERS + r"\b", re.IGNORECASE)
FALLBACK_DOT_SOURCE = re.compile(r"(?:^|[\s({`])\.(?=\s)")
FALLBACK_INPUT_REDIR = re.compile(r"(?<![<>&])<(?:>|(?![<&]))")
FALLBACK_ENV_TRIGGERS = (FALLBACK_READER, FALLBACK_DOT_SOURCE, FALLBACK_INPUT_REDIR)
FALLBACK_ENV_TARGET = re.compile(
    r"(?<![\w.-])\.env(?:\.(?!example(?![\w.-])|sample(?![\w.-])|template(?![\w.-]))[\w.-]+)?(?![\w.-])",
    re.IGNORECASE,
)
FALLBACK_GIT = re.compile(r"\bgit\b")
FALLBACK_DANGEROUS_GIT = [
    (
        re.compile(r"\bpush\b"),
        re.compile(
            r"\s--force(?:-with-lease(?:=[^\s;|&\"']*)?)?(?![\w-])|\s-[a-eg-zA-Z]*f[a-zA-Z]*(?![\w-])"
        ),
        "force push reescreve o histórico remoto",
    ),
    (
        re.compile(r"\breset\b"),
        re.compile(r"\s--hard(?![\w-])"),
        "git reset --hard descarta trabalho local",
    ),
    (
        re.compile(r"\bclean\b"),
        re.compile(r"\s--force(?![\w-])|\s-[a-eg-zA-Z]*f[a-zA-Z]*(?![\w-])"),
        "git clean -f apaga arquivos não versionados",
    ),
]
GIT_GLOBAL_OPTS_WITH_VALUE = {
    "-C",
    "-c",
    "--git-dir",
    "--work-tree",
    "--namespace",
    "--super-prefix",
    "--config-env",
}
ENV_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
REDIR_PREFIX = re.compile(r"^\d*<")
WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:[/\\]")
REMOTE_HOST_PREFIX = re.compile(r"^(?:\[[^\]]+\]|[^/\\:]+):")
MAX_PARSE_DEPTH = 8
SHELL_KEYWORDS = {"if", "then", "elif", "else", "do", "while", "until", "!", "{"}
WRAPPER_OPTS_WITH_VALUE = {
    "sudo": {
        "-u",
        "--user",
        "-g",
        "--group",
        "-h",
        "--host",
        "-p",
        "--prompt",
        "-r",
        "--role",
        "-t",
        "--type",
        "-C",
        "--close-from",
        "-D",
        "--chdir",
        "-R",
        "--chroot",
        "-T",
        "--command-timeout",
        "-U",
        "--other-user",
    },
    "env": {
        "-u",
        "--unset",
        "-C",
        "--chdir",
        "-P",
        "-S",
        "--split-string",
        "--block-signal",
        "--default-signal",
        "--ignore-signal",
    },
    "command": set(),
    "time": {"-f", "--format", "-o", "--output"},
    "builtin": set(),
    "exec": {"-a"},
    "nohup": set(),
    "nice": {"-n", "--adjustment"},
    "timeout": {"-k", "--kill-after", "-s", "--signal"},
}
POSIX_NESTED_SHELLS = {"sh", "bash", "zsh", "dash", "ash", "ksh"}
POWERSHELL_NESTED_SHELLS = {"powershell", "pwsh"}
NESTED_SHELLS = POSIX_NESTED_SHELLS | POWERSHELL_NESTED_SHELLS | {"cmd"}
INPUT_REDIR_OPS = {"<", "<>"}
ENV_SHORT_OPTS_WITH_VALUE = {"u", "C", "P"}
COMMAND_KEYS = {"command", "commandline", "cmd", "script"}


@dataclass
class ShellSegment:
    argv: list[str] = field(default_factory=list)
    input_redirs: list[str] = field(default_factory=list)


def _scan_backtick_substitution(
    command: str, start: int, in_double_quote: bool
) -> tuple[str, int]:
    """Extrai o conteúdo de uma substituição por crase `...`, retornando (conteúdo, próximo índice)."""
    i = start + 1
    n = len(command)
    chars: list[str] = []
    while i < n:
        ch = command[i]
        if ch == "\\" and i + 1 < n:
            nxt = command[i + 1]
            if nxt in ("\\", "`", "$") or (in_double_quote and nxt == '"'):
                chars.append(nxt)
                i += 2
                continue
        if ch == "`":
            return "".join(chars), i + 1
        chars.append(ch)
        i += 1
    raise ValueError("unbalanced backtick substitution")


def _scan_dollar_substitution(
    command: str, start: int, _depth: int = 0
) -> tuple[str, int]:
    """Extrai o conteúdo de uma substituição $(...), respeitando aspas e aninhamento."""
    if _depth > MAX_PARSE_DEPTH:
        raise ValueError("max recursion depth exceeded")
    i = start + 2
    n = len(command)
    depth = 1
    sub_quote: str | None = None
    at_word_start = True

    while i < n:
        ch = command[i]
        if sub_quote == "'":
            if ch == "'":
                sub_quote = None
            i += 1
            continue
        if sub_quote == '"':
            if ch == '"':
                sub_quote = None
                i += 1
            elif ch == "\\" and i + 1 < n and command[i + 1] in ('"', "\\", "$", "`"):
                i += 2
            elif ch == "$" and i + 1 < n and command[i + 1] == "(":
                _, i = _scan_dollar_substitution(command, i, _depth + 1)
            elif ch == "`":
                _, i = _scan_backtick_substitution(command, i, True)
            else:
                i += 1
            continue

        if ch in ("'", '"'):
            sub_quote = ch
            at_word_start = False
            i += 1
        elif ch == "\\" and i + 1 < n:
            at_word_start = False
            i += 2
        elif ch == "#" and at_word_start:
            while i < n and command[i] != "\n":
                i += 1
            at_word_start = True
        elif ch == "`":
            _, i = _scan_backtick_substitution(command, i, False)
            at_word_start = False
        elif ch == "$" and i + 1 < n and command[i + 1] == "(":
            _, i = _scan_dollar_substitution(command, i, _depth + 1)
            at_word_start = False
        elif ch == "(":
            depth += 1
            at_word_start = True
            i += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return command[start + 2 : i], i + 1
            at_word_start = True
            i += 1
        elif ch in (" ", "\t", "\n", "\r", ";", "|", "&"):
            at_word_start = True
            i += 1
        else:
            at_word_start = False
            i += 1

    raise ValueError("unbalanced command substitution")


def _build_shell_segment(raw_tokens: list[tuple[bool, str]]) -> ShellSegment:
    """Separa palavras de comando (argv) dos alvos de redirecionamento de entrada."""
    argv: list[str] = []
    input_redirs: list[str] = []
    idx = 0
    n = len(raw_tokens)
    while idx < n:
        is_redir, tok = raw_tokens[idx]
        if is_redir:
            op = tok.lstrip("0123456789")
            if idx + 1 < n and not raw_tokens[idx + 1][0]:
                target = raw_tokens[idx + 1][1]
                if op in INPUT_REDIR_OPS:
                    input_redirs.append(target)
                idx += 2
                continue
            idx += 1
            continue
        argv.append(tok)
        idx += 1
    return ShellSegment(argv=argv, input_redirs=input_redirs)


def parse_shell_segments(command: str, _depth: int = 0) -> list[ShellSegment]:
    """Divide um comando shell em segmentos estruturados (argv + input_redirs), extraindo subshells e substituições."""
    if _depth > MAX_PARSE_DEPTH:
        raise ValueError("max recursion depth exceeded")

    segments: list[ShellSegment] = []
    nested_segments: list[ShellSegment] = []
    raw_tokens: list[tuple[bool, str]] = []
    token: list[str] = []
    in_token = False
    token_quoted = False
    quote: str | None = None
    paren_depth = 0
    brace_depth = 0
    i = 0
    n = len(command)

    def flush_token():
        nonlocal in_token, token_quoted
        if in_token:
            raw_tokens.append((False, "".join(token)))
            token.clear()
            in_token = False
            token_quoted = False

    def flush_segment():
        flush_token()
        if raw_tokens:
            segment = _build_shell_segment(raw_tokens)
            if segment.argv or segment.input_redirs:
                segments.append(segment)
            raw_tokens.clear()

    while i < n:
        ch = command[i]
        if quote == "'":
            if ch == "'":
                quote = None
            else:
                token.append(ch)
            i += 1
            continue
        if quote == '"':
            if ch == '"':
                quote = None
                i += 1
            elif ch == "\\" and i + 1 < n and command[i + 1] in ('"', "\\", "$", "`"):
                i += 1
                token.append(command[i])
                i += 1
            elif ch == "$" and i + 1 < n and command[i + 1] == "(":
                inner, i = _scan_dollar_substitution(command, i, _depth + 1)
                nested_segments.extend(parse_shell_segments(inner, _depth + 1))
            elif ch == "`":
                inner, i = _scan_backtick_substitution(command, i, True)
                nested_segments.extend(parse_shell_segments(inner, _depth + 1))
            else:
                token.append(ch)
                i += 1
            continue

        if ch in ("'", '"'):
            quote = ch
            in_token = True
            token_quoted = True
            i += 1
        elif ch in (" ", "\t"):
            flush_token()
            i += 1
        elif ch == "#" and not in_token:
            while i < n and command[i] != "\n":
                i += 1
        elif ch == "$" and i + 1 < n and command[i + 1] == "(":
            inner, i = _scan_dollar_substitution(command, i, _depth + 1)
            nested_segments.extend(parse_shell_segments(inner, _depth + 1))
            in_token = True
            token_quoted = True
        elif ch == "`":
            inner, i = _scan_backtick_substitution(command, i, False)
            nested_segments.extend(parse_shell_segments(inner, _depth + 1))
            in_token = True
            token_quoted = True
        elif ch == "(":
            flush_segment()
            paren_depth += 1
            i += 1
        elif ch == ")":
            if paren_depth == 0:
                raise ValueError("unbalanced parenthesis")
            flush_segment()
            paren_depth -= 1
            i += 1
        elif (
            ch == "{"
            and not in_token
            and (i + 1 == n or command[i + 1] in (" ", "\t", "\n", "\r", ";"))
        ):
            flush_segment()
            brace_depth += 1
            i += 1
        elif (
            ch == "}"
            and not in_token
            and (
                i + 1 == n
                or command[i + 1] in (" ", "\t", "\n", "\r", ";", "|", "&", ")")
            )
        ):
            if brace_depth == 0:
                raise ValueError("unbalanced brace")
            flush_segment()
            brace_depth -= 1
            i += 1
        elif ch in (";", "\n", "\r", "|"):
            flush_segment()
            if ch == "|" and i + 1 < n and command[i + 1] in ("|", "&"):
                i += 1
            i += 1
        elif ch in ("<", ">"):
            fd = ""
            if (
                in_token
                and not token_quoted
                and token
                and all(c.isdigit() for c in token)
            ):
                fd = "".join(token)
                token.clear()
                in_token = False
                token_quoted = False
            else:
                flush_token()
            if ch == "<":
                if command[i : i + 3] in ("<<<", "<<-"):
                    op = command[i : i + 3]
                    i += 3
                elif command[i : i + 2] in ("<>", "<&", "<<"):
                    op = command[i : i + 2]
                    i += 2
                else:
                    op = "<"
                    i += 1
            else:
                if command[i : i + 2] in (">>", ">&", ">|"):
                    op = command[i : i + 2]
                    i += 2
                else:
                    op = ">"
                    i += 1
            raw_tokens.append((True, fd + op))
        elif ch == "&":
            if i + 1 < n and command[i + 1] == ">":
                flush_token()
                if command[i : i + 3] == "&>>":
                    raw_tokens.append((True, "&>>"))
                    i += 3
                else:
                    raw_tokens.append((True, "&>"))
                    i += 2
            else:
                flush_segment()
                if i + 1 < n and command[i + 1] == "&":
                    i += 1
                i += 1
        elif (
            ch == "\\"
            and i + 1 < n
            and command[i + 1]
            in (
                " ",
                "\t",
                '"',
                "'",
                ";",
                "|",
                "&",
                "\n",
                "(",
                ")",
                "{",
                "}",
                "$",
                "`",
                "<",
                ">",
            )
        ):
            i += 1
            token.append(command[i])
            in_token = True
            token_quoted = True
            i += 1
        else:
            token.append(ch)
            in_token = True
            i += 1

    if quote is not None:
        raise ValueError("unbalanced quote")
    if paren_depth != 0:
        raise ValueError("unbalanced parenthesis")
    if brace_depth != 0:
        raise ValueError("unbalanced brace")
    flush_segment()
    segments.extend(nested_segments)
    return segments


def split_shell_commands(command: str, _depth: int = 0) -> list[list[str]]:
    """Compatibilidade: retorna apenas as palavras de comando (argv) de cada segmento."""
    return [seg.argv for seg in parse_shell_segments(command, _depth) if seg.argv]


def _command_name(raw: str) -> str:
    if raw == ".":
        return "."
    name = Path(raw.replace("\\", "/")).name.lower()
    return name.removesuffix(".exe")


def _has_short_flag(arg: str, flag: str) -> bool:
    return (
        arg.startswith("-")
        and not arg.startswith("--")
        and len(arg) > 1
        and flag in arg[1:]
    )


def _normalize_reader_arg(arg: str) -> str:
    candidate = REDIR_PREFIX.sub("", arg).lstrip("@")
    if not WINDOWS_DRIVE.match(candidate):
        candidate = REMOTE_HOST_PREFIX.sub("", candidate)
    return candidate


def _is_secret_env_path(arg: str) -> bool:
    candidate = _normalize_reader_arg(arg)
    return bool(candidate and ENV_NAME.match(Path(candidate.replace("\\", "/")).name))


def _check_input_redirs(input_redirs: list[str]) -> str | None:
    for target in input_redirs:
        if _is_secret_env_path(target):
            return (
                "comando lê um arquivo .env: segredos não entram no contexto do agente"
            )
    return None


def _check_reader_segment(tokens: list[str]) -> str | None:
    if _command_name(tokens[0]) not in READER_COMMANDS:
        return None
    after_double_dash = False
    for arg in tokens[1:]:
        if not after_double_dash:
            if arg == "--":
                after_double_dash = True
                continue
            if arg.startswith("-"):
                if "=" in arg and _is_secret_env_path(arg.split("=", 1)[1]):
                    return "comando lê um arquivo .env: segredos não entram no contexto do agente"
                continue
        if _is_secret_env_path(arg):
            return (
                "comando lê um arquivo .env: segredos não entram no contexto do agente"
            )
    return None


def _check_git_segment(tokens: list[str]) -> str | None:
    if _command_name(tokens[0]) != "git":
        return None
    idx = 1
    subcmd = None
    while idx < len(tokens):
        tok = tokens[idx]
        if tok == "--":
            break
        if tok in GIT_GLOBAL_OPTS_WITH_VALUE:
            idx += 2
            continue
        if tok.startswith("-"):
            idx += 1
            continue
        subcmd = tok.lower()
        idx += 1
        break

    if subcmd not in ("push", "reset", "clean"):
        return None

    args = []
    for arg in tokens[idx:]:
        if arg == "--":
            break
        args.append(arg)

    if subcmd == "push":
        for arg in args:
            if (
                arg == "--force"
                or arg == "--force-with-lease"
                or arg.startswith("--force-with-lease=")
                or _has_short_flag(arg, "f")
            ):
                return "force push reescreve o histórico remoto; exige aprovação humana (AGENTS.md, regra 3). A pessoa roda o comando, se quiser"
    elif subcmd == "reset":
        if "--hard" in args:
            return "git reset --hard descarta trabalho local; exige aprovação humana (AGENTS.md, regra 3). A pessoa roda o comando, se quiser"
    elif subcmd == "clean":
        for arg in args:
            if arg == "--force" or _has_short_flag(arg, "f"):
                return "git clean -f apaga arquivos não versionados; exige aprovação humana (AGENTS.md, regra 3). A pessoa roda o comando, se quiser"
    return None


def _extract_env_split_string(tokens: list[str], idx: int) -> tuple[str | None, int]:
    """Extrai o payload de env -S, --split-string, --split-string=... ou flags curtas contendo S."""
    opt = tokens[idx]
    if opt in ("-S", "--split-string"):
        return (tokens[idx + 1] if idx + 1 < len(tokens) else ""), idx + 2
    if opt.startswith("--split-string="):
        return opt.split("=", 1)[1], idx + 1
    if opt.startswith("-") and not opt.startswith("--") and len(opt) > 1:
        for pos in range(1, len(opt)):
            flag = opt[pos]
            if flag in ENV_SHORT_OPTS_WITH_VALUE:
                return None, idx
            if flag == "S":
                if pos + 1 < len(opt):
                    return opt[pos + 1 :], idx + 1
                return (tokens[idx + 1] if idx + 1 < len(tokens) else ""), idx + 2
    return None, idx


def _unwrap_segment(tokens: list[str], _depth: int = 0) -> tuple[list[str], list[str]]:
    """Remove palavras-chave de controle, atribuições de ambiente e wrappers comuns no início do segmento."""
    idx = 0
    n = len(tokens)
    split_payloads: list[str] = []
    splice_count = 0
    while idx < n:
        tok = tokens[idx]
        if tok in SHELL_KEYWORDS or ENV_ASSIGNMENT.match(tok):
            idx += 1
            continue
        cmd = _command_name(tok)
        if cmd in WRAPPER_OPTS_WITH_VALUE:
            opts_with_value = WRAPPER_OPTS_WITH_VALUE[cmd]
            idx += 1
            while idx < n:
                opt = tokens[idx]
                if opt == "--":
                    idx += 1
                    break
                if cmd == "env":
                    payload, next_idx = _extract_env_split_string(tokens, idx)
                    if payload is not None:
                        split_payloads.append(payload)
                        idx = next_idx
                        if idx < n and splice_count < MAX_PARSE_DEPTH:
                            try:
                                parsed = parse_shell_segments(payload, _depth + 1)
                            except ValueError:
                                parsed = []
                            if len(parsed) == 1 and parsed[0].argv:
                                tokens = [*parsed[0].argv, *tokens[idx:]]
                                idx = 0
                                n = len(tokens)
                                splice_count += 1
                        continue
                if opt in opts_with_value:
                    idx += 2
                    continue
                if opt.startswith("-") and len(opt) > 1:
                    idx += 1
                    continue
                break
            if cmd == "timeout" and idx < n:
                idx += 1  # pula o argumento posicional de duração
            continue
        break
    return tokens[idx:], split_payloads


def _extract_nested_shell_command(tokens: list[str]) -> str | None:
    """Extrai o script inline de invocações de shell aninhado (sh -c, bash -lc, cmd /c, pwsh -Command, etc.)."""
    cmd = _command_name(tokens[0])
    if cmd not in NESTED_SHELLS:
        return None
    idx = 1
    n = len(tokens)
    if cmd in POSIX_NESTED_SHELLS:
        has_c = False
        while idx < n:
            tok = tokens[idx]
            if tok in ("--", "-"):
                idx += 1
                break
            if tok in ("-o", "+o", "-O", "+O"):
                idx += 2
                continue
            if tok.startswith("--command="):
                return tok.split("=", 1)[1]
            if tok in ("-c", "--command") or _has_short_flag(tok, "c"):
                has_c = True
                idx += 1
                continue
            if tok.startswith(("-", "+")):
                idx += 1
                continue
            break
        return tokens[idx] if has_c and idx < n else None
    if cmd == "cmd":
        while idx < n:
            tok = tokens[idx].lower()
            if tok in ("/c", "/k"):
                if idx + 1 >= n:
                    return None
                return tokens[idx + 1] if idx + 2 == n else " ".join(tokens[idx + 1 :])
            if tok.startswith("/"):
                idx += 1
                continue
            break
        return None
    if cmd in POWERSHELL_NESTED_SHELLS:
        while idx < n:
            tok = tokens[idx]
            if tok == "--":
                break
            if tok.lower() in ("-command", "-c"):
                if idx + 1 >= n:
                    return None
                return tokens[idx + 1] if idx + 2 == n else " ".join(tokens[idx + 1 :])
            idx += 1
        return None
    return None


def _check_command_fallback(command: str) -> str | None:
    segments = FALLBACK_SEGMENT_SPLIT.split(command)
    for seg in segments:
        for trigger_re in FALLBACK_ENV_TRIGGERS:
            m_trigger = trigger_re.search(seg)
            if m_trigger and FALLBACK_ENV_TARGET.search(seg, m_trigger.end()):
                return "comando lê um arquivo .env: segredos não entram no contexto do agente"
    git_segments = [
        (seg, m_git.end())
        for seg in segments
        if (m_git := FALLBACK_GIT.search(seg)) is not None
    ]
    for subcommand_re, flag_re, why in FALLBACK_DANGEROUS_GIT:
        for seg, git_end in git_segments:
            m_sub = subcommand_re.search(seg, git_end)
            if m_sub and flag_re.search(seg, m_sub.end()):
                return f"{why}; exige aprovação humana (AGENTS.md, regra 3). A pessoa roda o comando, se quiser"
    return None


def check_command(command: str, _depth: int = 0) -> str | None:
    if _depth > MAX_PARSE_DEPTH:
        return _check_command_fallback(command)
    try:
        segments = parse_shell_segments(command, _depth)
    except ValueError:
        return _check_command_fallback(command)
    for raw_segment in segments:
        reason = _check_input_redirs(raw_segment.input_redirs)
        if reason:
            return reason
        segment, split_payloads = _unwrap_segment(raw_segment.argv, _depth)
        for payload in split_payloads:
            reason = check_command(payload, _depth + 1)
            if reason:
                return reason
        if not segment:
            continue
        reason = _check_reader_segment(segment) or _check_git_segment(segment)
        if reason:
            return reason
        nested = _extract_nested_shell_command(segment)
        if nested:
            reason = check_command(nested, _depth + 1)
            if reason:
                return reason
    return None


def collect(node, commands, paths, key=""):
    """Separa, nos argumentos da ferramenta, o que é comando do que é caminho (conteúdo é ignorado)."""
    if isinstance(node, dict):
        for k, v in node.items():
            collect(v, commands, paths, str(k).lower())
    elif isinstance(node, list):
        for v in node:
            collect(v, commands, paths, key)
    elif isinstance(node, str):
        if key in COMMAND_KEYS:
            commands.append(node)
        elif "path" in key or "file" in key or key in {"target", "uri"}:
            paths.append(node)


def tool_args(event: dict):
    for key in (
        "tool_input",
        "toolInput",
        "toolCall",
        "tool_call",
        "input",
        "arguments",
    ):
        if key in event:
            return event[key]
    return event


def find_violation(event: dict) -> str | None:
    commands: list[str] = []
    paths: list[str] = []
    collect(tool_args(event), commands, paths)
    for p in paths:
        if ENV_NAME.match(Path(p.replace("\\", "/")).name):
            return f"leitura de {Path(p).name} bloqueada: segredos não entram no contexto do agente"
    for c in commands:
        reason = check_command(c)
        if reason:
            return reason
    return None


def block(agent: str, reason: str) -> int:
    if agent == "antigravity":
        print(json.dumps({"decision": "deny", "reason": reason}, ensure_ascii=False))
        return 0
    print(f"ideias guard: {reason}", file=sys.stderr)
    return 2  # Claude e Codex: exit 2 bloqueia e devolve o stderr ao agente


def load_verify() -> str:
    try:
        raw = CONFIG.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""
    except UnicodeDecodeError as err:
        raise ValueError(
            ".agents/ideias.json: arquivo não está em UTF-8; converta para UTF-8 e tente novamente"
        ) from err
    except OSError as err:
        detail = err.strerror or str(err)
        raise ValueError(
            f".agents/ideias.json: erro ao ler arquivo ({detail}); verifique permissões e se o arquivo está acessível"
        ) from err
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as err:
        raise ValueError(
            f".agents/ideias.json: JSON inválido ({err.msg}, linha {err.lineno}, coluna {err.colno})"
        ) from err
    if not isinstance(data, dict):
        raise ValueError(".agents/ideias.json: JSON deve ser um objeto ({...})")  # noqa: TRY004
    verify = data.get("verify", "")
    if not isinstance(verify, str):
        raise ValueError('.agents/ideias.json: campo "verify" deve ser uma string')  # noqa: TRY004
    return verify.strip()


def run_verify(verify: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        verify,
        shell=True,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
        check=False,
    )


def has_changes() -> bool:
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return out.returncode == 0 and bool(out.stdout.strip())


def failure_counter() -> Path:
    key = hashlib.sha1(str(ROOT).encode("utf-8")).hexdigest()[:12]
    return Path(tempfile.gettempdir()) / f"ideias-guard-{key}.count"


def stop(agent: str, event: dict) -> int:
    if not has_changes():
        return 0
    config_error = None
    verify = ""
    try:
        verify = load_verify()
    except ValueError as err:
        config_error = str(err)
    if not config_error and not verify:
        return 0
    counter = failure_counter()
    failures = (
        int(counter.read_text())
        if counter.is_file() and counter.read_text().strip().isdigit()
        else 0
    )
    if event.get("stop_hook_active") or failures >= MAX_STOP_FAILURES:
        counter.unlink(missing_ok=True)
        print(
            "ideias guard: verificação continua falhando; registre o bloqueio em STATE.md como FAIL.",
            file=sys.stderr,
        )
        return 0
    if config_error:
        counter.write_text(str(failures + 1))
        return block(
            agent,
            f"{config_error}. Corrija antes de encerrar ou registre FAIL no STATE.md.",
        )
    try:
        result = run_verify(verify)
    except subprocess.TimeoutExpired:
        print(
            f"ideias guard: `{verify}` passou de 15 min; registre NOT_RUN no STATE.md.",
            file=sys.stderr,
        )
        return 0
    if result.returncode == 0:
        counter.unlink(missing_ok=True)
        return 0
    counter.write_text(str(failures + 1))
    tail = "\n".join((result.stdout + result.stderr).strip().splitlines()[-30:])
    return block(
        agent,
        f"`{verify}` falhou (código {result.returncode}). Corrija antes de encerrar ou registre FAIL no STATE.md.\n{tail}",
    )


def main(argv: list[str]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if isinstance(sys.stderr, io.TextIOWrapper):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    mode = argv[0] if argv else ""
    if mode in ("-h", "--help") or (
        mode in ("pre", "stop", "verify")
        and any(arg in ("-h", "--help") for arg in argv[1:])
    ):
        print(__doc__.strip())
        return 0
    agent = argv[1] if len(argv) > 1 else "claude"
    if mode == "verify":
        try:
            verify = load_verify()
        except ValueError as err:
            print(f"erro: {err}", file=sys.stderr)
            return 1
        if not verify:
            print('NOT_RUN: defina "verify" em .agents/ideias.json')
            return 1
        print(f"$ {verify}", flush=True)
        return subprocess.run(verify, shell=True, cwd=ROOT, check=False).returncode
    if mode not in ("pre", "stop"):
        print(__doc__.strip(), file=sys.stderr)
        return 1  # erro de uso não bloqueia (2 bloquearia a ferramenta)
    try:
        raw = sys.stdin.read()
        event = json.loads(raw) if raw.strip() else {}
    except ValueError:
        event = {}
    if not isinstance(event, dict):
        event = {}
    if mode == "pre":
        reason = find_violation(event)
        return block(agent, reason) if reason else 0
    return stop(agent, event)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
