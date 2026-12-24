#!/usr/bin/env python3
"""Guarda do Ideias Standard: um script para os hooks do Claude Code, do Codex e do Antigravity.

Uso:
  guard.py pre <claude|codex|antigravity>   hook antes de ferramenta (JSON no stdin)
  guard.py stop <claude|codex|antigravity>  hook de fim: roda o `verify` se há mudança no git
  guard.py verify                           roda o `verify` de .agents/ideias.json à mão

Bloqueia: leitura de .env* (exceto .env.example/.sample/.template), git push --force/-f,
git reset --hard e git clean -f. Só biblioteca padrão.
"""

import contextlib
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
VERIFY_TIMEOUT_SECONDS = (
    540  # 9 min (< 600s dos hooks para emitir NOT_RUN antes do kill)
)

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


DOUBLE_QUOTE_ESCAPES = ('"', "\\", "$", "`")
UNQUOTED_ESCAPES = frozenset(
    (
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
)
DOLLAR_WORD_DELIMITERS = frozenset((" ", "\t", "\n", "\r", ";", "|", "&"))
BRACE_OPEN_FOLLOWERS = frozenset((" ", "\t", "\n", "\r", ";"))
BRACE_CLOSE_FOLLOWERS = frozenset((" ", "\t", "\n", "\r", ";", "|", "&", ")"))


@dataclass
class ShellSegment:
    argv: list[str] = field(default_factory=list)
    input_redirs: list[str] = field(default_factory=list)


def _skip_comment(command: str, idx: int) -> int:
    """Avança o cursor até o fim da linha de um comentário `#`."""
    n = len(command)
    while idx < n and command[idx] != "\n":
        idx += 1
    return idx


def _consume_single_quoted_unit(command: str, idx: int) -> tuple[str | None, int]:
    """Consome um caractere dentro de aspas simples; retorna (None, next_idx) ao fechar."""
    ch = command[idx]
    if ch == "'":
        return None, idx + 1
    return ch, idx + 1


def _consume_double_quoted_unit(
    command: str, idx: int, depth: int
) -> tuple[str, str | None, int]:
    """Consome uma unidade dentro de aspas duplas: ('end'|'char'|'sub', valor, next_idx)."""
    ch = command[idx]
    n = len(command)
    if ch == '"':
        return "end", None, idx + 1
    if ch == "\\" and idx + 1 < n and command[idx + 1] in DOUBLE_QUOTE_ESCAPES:
        return "char", command[idx + 1], idx + 2
    if ch == "$" and idx + 1 < n and command[idx + 1] == "(":
        inner, next_idx = _scan_dollar_substitution(command, idx, depth + 1)
        return "sub", inner, next_idx
    if ch == "`":
        inner, next_idx = _scan_backtick_substitution(command, idx, True)
        return "sub", inner, next_idx
    return "char", ch, idx + 1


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


def _step_dollar_unquoted(
    command: str, idx: int, depth: int, paren_depth: int, at_word_start: bool
) -> tuple[int, int, str | None, bool]:
    """Processa um passo fora de aspas dentro de `$(...)`."""
    ch = command[idx]
    n = len(command)
    if ch in ("'", '"'):
        return idx + 1, paren_depth, ch, False
    if ch == "\\" and idx + 1 < n:
        return idx + 2, paren_depth, None, False
    if ch == "#" and at_word_start:
        return _skip_comment(command, idx), paren_depth, None, True
    if ch == "`":
        _, next_idx = _scan_backtick_substitution(command, idx, False)
        return next_idx, paren_depth, None, False
    if ch == "$" and idx + 1 < n and command[idx + 1] == "(":
        _, next_idx = _scan_dollar_substitution(command, idx, depth + 1)
        return next_idx, paren_depth, None, False
    if ch == "(":
        return idx + 1, paren_depth + 1, None, True
    if ch == ")":
        return idx + 1, paren_depth - 1, None, True
    return idx + 1, paren_depth, None, ch in DOLLAR_WORD_DELIMITERS


def _scan_dollar_substitution(
    command: str, start: int, _depth: int = 0
) -> tuple[str, int]:
    """Extrai o conteúdo de uma substituição $(...), respeitando aspas e aninhamento."""
    if _depth > MAX_PARSE_DEPTH:
        raise ValueError("max recursion depth exceeded")
    i = start + 2
    n = len(command)
    paren_depth = 1
    sub_quote: str | None = None
    at_word_start = True
    while i < n:
        if sub_quote == "'":
            ch, i = _consume_single_quoted_unit(command, i)
            if ch is None:
                sub_quote = None
            continue
        if sub_quote == '"':
            kind, _, i = _consume_double_quoted_unit(command, i, _depth)
            if kind == "end":
                sub_quote = None
            continue
        i, paren_depth, sub_quote, at_word_start = _step_dollar_unquoted(
            command, i, _depth, paren_depth, at_word_start
        )
        if paren_depth == 0:
            return command[start + 2 : i - 1], i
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


class _ShellScanner:
    """Scanner interno para dividir comandos shell em segmentos estruturados."""

    def __init__(self, command: str, depth: int = 0) -> None:
        self.command = command
        self.depth = depth
        self.n = len(command)
        self.i = 0
        self.quote: str | None = None
        self.in_token = False
        self.token_quoted = False
        self.paren_depth = 0
        self.brace_depth = 0
        self.token: list[str] = []
        self.raw_tokens: list[tuple[bool, str]] = []
        self.segments: list[ShellSegment] = []
        self.nested_segments: list[ShellSegment] = []

    def parse(self) -> list[ShellSegment]:
        while self.i < self.n:
            if self.quote == "'":
                self._step_single_quote()
            elif self.quote == '"':
                self._step_double_quote()
            else:
                self._step_unquoted()
        if self.quote is not None:
            raise ValueError("unbalanced quote")
        if self.paren_depth != 0:
            raise ValueError("unbalanced parenthesis")
        if self.brace_depth != 0:
            raise ValueError("unbalanced brace")
        self._flush_segment()
        self.segments.extend(self.nested_segments)
        return self.segments

    def _flush_token(self) -> None:
        if self.in_token:
            self.raw_tokens.append((False, "".join(self.token)))
            self.token.clear()
            self.in_token = False
            self.token_quoted = False

    def _flush_segment(self) -> None:
        self._flush_token()
        if self.raw_tokens:
            segment = _build_shell_segment(self.raw_tokens)
            if segment.argv or segment.input_redirs:
                self.segments.append(segment)
            self.raw_tokens.clear()

    def _step_single_quote(self) -> None:
        ch, self.i = _consume_single_quoted_unit(self.command, self.i)
        if ch is None:
            self.quote = None
        else:
            self.token.append(ch)

    def _step_double_quote(self) -> None:
        kind, payload, self.i = _consume_double_quoted_unit(
            self.command, self.i, self.depth
        )
        if kind == "end":
            self.quote = None
        elif kind == "sub" and payload is not None:
            self.nested_segments.extend(parse_shell_segments(payload, self.depth + 1))
        elif payload is not None:
            self.token.append(payload)

    def _consume_substitution(self, ch: str) -> bool:
        if ch == "$" and self.i + 1 < self.n and self.command[self.i + 1] == "(":
            inner, self.i = _scan_dollar_substitution(
                self.command, self.i, self.depth + 1
            )
        elif ch == "`":
            inner, self.i = _scan_backtick_substitution(self.command, self.i, False)
        else:
            return False
        self.nested_segments.extend(parse_shell_segments(inner, self.depth + 1))
        self.in_token = True
        self.token_quoted = True
        return True

    def _consume_grouping(self, ch: str) -> bool:
        if ch == "(":
            self._flush_segment()
            self.paren_depth += 1
            self.i += 1
            return True
        if ch == ")":
            if self.paren_depth == 0:
                raise ValueError("unbalanced parenthesis")
            self._flush_segment()
            self.paren_depth -= 1
            self.i += 1
            return True
        return self._consume_brace(ch)

    def _consume_brace(self, ch: str) -> bool:
        nxt_end = self.i + 1 == self.n
        if (
            ch == "{"
            and not self.in_token
            and (nxt_end or self.command[self.i + 1] in BRACE_OPEN_FOLLOWERS)
        ):
            self._flush_segment()
            self.brace_depth += 1
            self.i += 1
            return True
        if (
            ch == "}"
            and not self.in_token
            and (nxt_end or self.command[self.i + 1] in BRACE_CLOSE_FOLLOWERS)
        ):
            if self.brace_depth == 0:
                raise ValueError("unbalanced brace")
            self._flush_segment()
            self.brace_depth -= 1
            self.i += 1
            return True
        return False

    def _take_fd_prefix(self) -> str:
        if (
            self.in_token
            and not self.token_quoted
            and self.token
            and all(c.isdigit() for c in self.token)
        ):
            fd = "".join(self.token)
            self.token.clear()
            self.in_token = False
            self.token_quoted = False
            return fd
        self._flush_token()
        return ""

    def _consume_redirection(self, ch: str) -> bool:
        if ch == "&" and self.i + 1 < self.n and self.command[self.i + 1] == ">":
            self._flush_token()
            op = "&>>" if self.command[self.i : self.i + 3] == "&>>" else "&>"
            self.raw_tokens.append((True, op))
            self.i += len(op)
            return True
        if ch not in ("<", ">"):
            return False
        fd = self._take_fd_prefix()
        if ch == "<":
            if self.command[self.i : self.i + 3] in ("<<<", "<<-"):
                op = self.command[self.i : self.i + 3]
            elif self.command[self.i : self.i + 2] in ("<>", "<&", "<<"):
                op = self.command[self.i : self.i + 2]
            else:
                op = "<"
        elif self.command[self.i : self.i + 2] in (">>", ">&", ">|"):
            op = self.command[self.i : self.i + 2]
        else:
            op = ">"
        self.i += len(op)
        self.raw_tokens.append((True, fd + op))
        return True

    def _consume_operator(self, ch: str) -> bool:
        if ch in (";", "\n", "\r", "|"):
            self._flush_segment()
            if (
                ch == "|"
                and self.i + 1 < self.n
                and self.command[self.i + 1] in ("|", "&")
            ):
                self.i += 1
            self.i += 1
            return True
        if ch == "&":
            self._flush_segment()
            if self.i + 1 < self.n and self.command[self.i + 1] == "&":
                self.i += 1
            self.i += 1
            return True
        return False

    def _consume_unquoted_escape(self) -> bool:
        if (
            self.command[self.i] == "\\"
            and self.i + 1 < self.n
            and self.command[self.i + 1] in UNQUOTED_ESCAPES
        ):
            self.token.append(self.command[self.i + 1])
            self.in_token = True
            self.token_quoted = True
            self.i += 2
            return True
        return False

    def _step_unquoted(self) -> None:
        ch = self.command[self.i]
        if ch in ("'", '"'):
            self.quote = ch
            self.in_token = True
            self.token_quoted = True
            self.i += 1
        elif ch in (" ", "\t"):
            self._flush_token()
            self.i += 1
        elif ch == "#" and not self.in_token:
            self.i = _skip_comment(self.command, self.i)
        elif (
            self._consume_substitution(ch)
            or self._consume_grouping(ch)
            or self._consume_redirection(ch)
            or self._consume_operator(ch)
            or self._consume_unquoted_escape()
        ):
            return
        else:
            self.token.append(ch)
            self.in_token = True
            self.i += 1


def parse_shell_segments(command: str, _depth: int = 0) -> list[ShellSegment]:
    """Divide um comando shell em segmentos estruturados (argv + input_redirs), extraindo subshells e substituições."""
    if _depth > MAX_PARSE_DEPTH:
        raise ValueError("max recursion depth exceeded")
    return _ShellScanner(command, _depth).parse()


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
        timeout=VERIFY_TIMEOUT_SECONDS,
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


def _read_failure_count(counter: Path) -> int:
    if not counter.is_file():
        return 0
    try:
        raw = counter.read_text(encoding="utf-8").strip()
    except OSError:
        return 0
    return int(raw) if raw.isdigit() else 0


def _clear_failure_count(counter: Path) -> None:
    with contextlib.suppress(OSError):
        counter.unlink(missing_ok=True)


def _write_failure_count(counter: Path, failures: int) -> None:
    with contextlib.suppress(OSError):
        counter.write_text(str(failures), encoding="utf-8")


def _handle_stop_failure(
    agent: str,
    counter: Path,
    prior_failures: int,
    block_reason: str,
    limit_message: str,
) -> int:
    failures = prior_failures + 1
    if failures >= MAX_STOP_FAILURES:
        _clear_failure_count(counter)
        print(f"ideias guard: {limit_message}", file=sys.stderr)
        return 0
    _write_failure_count(counter, failures)
    return block(agent, block_reason)


def stop(agent: str, event: dict) -> int:
    counter = failure_counter()
    if not has_changes():
        _clear_failure_count(counter)
        return 0
    config_error = None
    verify = ""
    try:
        verify = load_verify()
    except ValueError as err:
        config_error = str(err)
    if not config_error and not verify:
        _clear_failure_count(counter)
        return 0
    prior_failures = _read_failure_count(counter)
    if event.get("stop_hook_active"):
        prior_failures = max(prior_failures, 1)
    if config_error:
        return _handle_stop_failure(
            agent,
            counter,
            prior_failures,
            f"{config_error}. Corrija antes de encerrar ou registre FAIL no STATE.md.",
            f"{config_error}. Verificação continua falhando; registre o bloqueio em STATE.md como FAIL.",
        )
    try:
        result = run_verify(verify)
    except subprocess.TimeoutExpired:
        _clear_failure_count(counter)
        minutes = VERIFY_TIMEOUT_SECONDS // 60
        print(
            f"ideias guard: `{verify}` passou de {minutes} min; registre NOT_RUN no STATE.md.",
            file=sys.stderr,
        )
        return 0
    if result.returncode == 0:
        _clear_failure_count(counter)
        return 0
    tail = "\n".join((result.stdout + result.stderr).strip().splitlines()[-30:])
    detail = f"\n{tail}" if tail else ""
    return _handle_stop_failure(
        agent,
        counter,
        prior_failures,
        f"`{verify}` falhou (código {result.returncode}). Corrija antes de encerrar ou registre FAIL no STATE.md.{detail}",
        f"`{verify}` falhou (código {result.returncode}). Verificação continua falhando; registre o bloqueio em STATE.md como FAIL.{detail}",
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
        rc = subprocess.run(verify, shell=True, cwd=ROOT, check=False).returncode
        if rc == 0:
            _clear_failure_count(failure_counter())
        return rc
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
