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
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / ".agents" / "ideias.json"
MAX_STOP_FAILURES = 3  # depois disso deixa encerrar, para não prender o agente num loop

ENV_NAME = re.compile(r"^\.env(\.(?!example$|sample$|template$)[\w.-]+)?$")
READER_COMMANDS = {
    "cat", "type", "less", "more", "head", "tail", "bat", "nl", "grep", "rg",
    "sed", "awk", "source", "strings", "xxd", "od", "base64", "cp", "scp",
    "curl", "get-content", "gc", "select-string",
}
READERS = "(" + "|".join(sorted(READER_COMMANDS)) + ")"
ENV_IN_COMMAND = re.compile(
    READERS + r"\b[^|;&\n]*?(?<![\w.-])\.env(?:\.(?!example(?![\w.-])|sample(?![\w.-])|template(?![\w.-]))[\w.-]+)?(?![\w.-])",
    re.IGNORECASE,
)
DANGEROUS = [
    (re.compile(r"\bgit\b[^|;&\n]*\bpush\b[^|;&\n]*(\s--force(?:-with-lease(?:=[^\s;|&\"']*)?)?(?![\w-])|\s-[a-zA-Z]*f[a-zA-Z]*(?![\w-]))"),
     "force push reescreve o histórico remoto"),
    (re.compile(r"\bgit\b[^|;&\n]*\breset\b[^|;&\n]*\s--hard(?![\w-])"),
     "git reset --hard descarta trabalho local"),
    (re.compile(r"\bgit\b[^|;&\n]*\bclean\b[^|;&\n]*(\s--force(?![\w-])|\s-[a-zA-Z]*f[a-zA-Z]*(?![\w-]))"),
     "git clean -f apaga arquivos não versionados"),
]
GIT_GLOBAL_OPTS_WITH_VALUE = {
    "-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env",
}
ENV_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
COMMAND_KEYS = {"command", "commandline", "cmd", "script"}


def split_shell_commands(command: str) -> list[list[str]]:
    """Divide um comando shell em segmentos simples e tokens, preservando barras invertidas do Windows."""
    segments: list[list[str]] = []
    tokens: list[str] = []
    token: list[str] = []
    in_token = False
    quote: str | None = None
    i = 0
    n = len(command)

    def flush_token():
        nonlocal in_token
        if in_token:
            tokens.append("".join(token))
            token.clear()
            in_token = False

    def flush_segment():
        flush_token()
        if tokens:
            segments.append(list(tokens))
            tokens.clear()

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
            elif ch == "\\" and i + 1 < n and command[i + 1] in ('"', "\\"):
                i += 1
                token.append(command[i])
            else:
                token.append(ch)
            i += 1
            continue

        if ch in ("'", '"'):
            quote = ch
            in_token = True
        elif ch in (" ", "\t"):
            flush_token()
        elif ch == "#" and not in_token:
            while i < n and command[i] != "\n":
                i += 1
            continue
        elif ch in (";", "\n", "\r", "|"):
            flush_segment()
            if ch == "|" and i + 1 < n and command[i + 1] in ("|", "&"):
                i += 1
        elif ch == "&":
            if token and token[-1] in (">", "<"):
                token.append(ch)
            else:
                flush_segment()
                if i + 1 < n and command[i + 1] == "&":
                    i += 1
        elif ch == "\\" and i + 1 < n and command[i + 1] in (" ", "\t", '"', "'", ";", "|", "&", "\n"):
            i += 1
            token.append(command[i])
            in_token = True
        else:
            token.append(ch)
            in_token = True
        i += 1

    if quote is not None:
        raise ValueError("unbalanced quote")
    flush_segment()
    return segments


def _command_name(raw: str) -> str:
    name = Path(raw.replace("\\", "/")).name.lower()
    return name.removesuffix(".exe")


def _has_short_flag(arg: str, flag: str) -> bool:
    return arg.startswith("-") and not arg.startswith("--") and len(arg) > 1 and flag in arg[1:]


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
                if "=" in arg:
                    candidate = arg.split("=", 1)[1]
                    if candidate and ENV_NAME.match(Path(candidate.replace("\\", "/")).name):
                        return "comando lê um arquivo .env: segredos não entram no contexto do agente"
                continue
        candidate = arg.lstrip("<")
        if candidate and ENV_NAME.match(Path(candidate.replace("\\", "/")).name):
            return "comando lê um arquivo .env: segredos não entram no contexto do agente"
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
            if arg == "--force" or arg == "--force-with-lease" or arg.startswith("--force-with-lease=") or _has_short_flag(arg, "f"):
                return "force push reescreve o histórico remoto; exige aprovação humana (AGENTS.md, regra 3). A pessoa roda o comando, se quiser"
    elif subcmd == "reset":
        if "--hard" in args:
            return "git reset --hard descarta trabalho local; exige aprovação humana (AGENTS.md, regra 3). A pessoa roda o comando, se quiser"
    elif subcmd == "clean":
        for arg in args:
            if arg == "--force" or _has_short_flag(arg, "f"):
                return "git clean -f apaga arquivos não versionados; exige aprovação humana (AGENTS.md, regra 3). A pessoa roda o comando, se quiser"
    return None


def _check_command_fallback(command: str) -> str | None:
    if ENV_IN_COMMAND.search(command):
        return "comando lê um arquivo .env: segredos não entram no contexto do agente"
    for pattern, why in DANGEROUS:
        if pattern.search(command):
            return f"{why}; exige aprovação humana (AGENTS.md, regra 3). A pessoa roda o comando, se quiser"
    return None


def check_command(command: str) -> str | None:
    try:
        segments = split_shell_commands(command)
    except ValueError:
        return _check_command_fallback(command)
    for tokens in segments:
        start = 0
        while start < len(tokens) and ENV_ASSIGNMENT.match(tokens[start]):
            start += 1
        if start >= len(tokens):
            continue
        segment = tokens[start:]
        reason = _check_reader_segment(segment) or _check_git_segment(segment)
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
    for key in ("tool_input", "toolInput", "toolCall", "tool_call", "input", "arguments"):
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
    return subprocess.run(verify, shell=True, cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900, check=False)


def has_changes() -> bool:
    try:
        out = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, timeout=30, check=False)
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
    failures = int(counter.read_text()) if counter.is_file() and counter.read_text().strip().isdigit() else 0
    if event.get("stop_hook_active") or failures >= MAX_STOP_FAILURES:
        counter.unlink(missing_ok=True)
        print("ideias guard: verificação continua falhando; registre o bloqueio em STATE.md como FAIL.", file=sys.stderr)
        return 0
    if config_error:
        counter.write_text(str(failures + 1))
        return block(agent, f"{config_error}. Corrija antes de encerrar ou registre FAIL no STATE.md.")
    try:
        result = run_verify(verify)
    except subprocess.TimeoutExpired:
        print(f"ideias guard: `{verify}` passou de 15 min; registre NOT_RUN no STATE.md.", file=sys.stderr)
        return 0
    if result.returncode == 0:
        counter.unlink(missing_ok=True)
        return 0
    counter.write_text(str(failures + 1))
    tail = "\n".join((result.stdout + result.stderr).strip().splitlines()[-30:])
    return block(agent, f"`{verify}` falhou (código {result.returncode}). Corrija antes de encerrar ou registre FAIL no STATE.md.\n{tail}")


def main(argv: list[str]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if isinstance(sys.stderr, io.TextIOWrapper):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    mode = argv[0] if argv else ""
    if mode in ("-h", "--help") or (mode in ("pre", "stop", "verify") and any(arg in ("-h", "--help") for arg in argv[1:])):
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
            print("NOT_RUN: defina \"verify\" em .agents/ideias.json")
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
