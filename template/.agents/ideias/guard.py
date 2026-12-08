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
READERS = r"(cat|type|less|more|head|tail|bat|nl|grep|rg|sed|awk|source|strings|xxd|od|base64|cp|scp|curl|get-content|gc|select-string)"
ENV_IN_COMMAND = re.compile(
    READERS + r"\b[^|;&\n]*?(?<![\w.-])\.env(?:\.(?!example\b|sample\b|template\b)[\w-]+)?(?![\w.-])", re.I
)
DANGEROUS = [
    (re.compile(r"\bgit\b[^|;&\n]*\bpush\b[^|;&\n]*(\s--force(-with-lease)?\b|\s-f\b)"),
     "force push reescreve o histórico remoto"),
    (re.compile(r"\bgit\b[^|;&\n]*\breset\b[^|;&\n]*\s--hard\b"), "git reset --hard descarta trabalho local"),
    (re.compile(r"\bgit\b[^|;&\n]*\bclean\b[^|;&\n]*\s-[a-z]*f"), "git clean -f apaga arquivos não versionados"),
]
COMMAND_KEYS = {"command", "commandline", "cmd", "script"}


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
    commands, paths = [], []
    collect(tool_args(event), commands, paths)
    for p in paths:
        if ENV_NAME.match(Path(p.replace("\\", "/")).name):
            return f"leitura de {Path(p).name} bloqueada: segredos não entram no contexto do agente"
    for c in commands:
        if ENV_IN_COMMAND.search(c):
            return "comando lê um arquivo .env: segredos não entram no contexto do agente"
        for pattern, why in DANGEROUS:
            if pattern.search(c):
                return f"{why}; exige aprovação humana (AGENTS.md, regra 3). A pessoa roda o comando, se quiser"
    return None


def block(agent: str, reason: str) -> int:
    if agent == "antigravity":
        print(json.dumps({"decision": "deny", "reason": reason}, ensure_ascii=False))
        return 0
    print(f"ideias guard: {reason}", file=sys.stderr)
    return 2  # Claude e Codex: exit 2 bloqueia e devolve o stderr ao agente


def load_verify() -> str:
    try:
        return str(json.loads(CONFIG.read_text(encoding="utf-8")).get("verify", "")).strip()
    except (OSError, ValueError):
        return ""


def run_verify(verify: str) -> subprocess.CompletedProcess:
    return subprocess.run(verify, shell=True, cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900)


def has_changes() -> bool:
    try:
        out = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return out.returncode == 0 and bool(out.stdout.strip())


def failure_counter() -> Path:
    key = hashlib.sha1(str(ROOT).encode("utf-8")).hexdigest()[:12]
    return Path(tempfile.gettempdir()) / f"ideias-guard-{key}.count"


def stop(agent: str, event: dict) -> int:
    verify = load_verify()
    if not verify or not has_changes():
        return 0
    counter = failure_counter()
    failures = int(counter.read_text()) if counter.is_file() and counter.read_text().strip().isdigit() else 0
    if event.get("stop_hook_active") or failures >= MAX_STOP_FAILURES:
        counter.unlink(missing_ok=True)
        print("ideias guard: verificação continua falhando; registre o bloqueio em STATE.md como FAIL.", file=sys.stderr)
        return 0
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
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    mode = argv[0] if argv else ""
    agent = argv[1] if len(argv) > 1 else "claude"
    if mode == "verify":
        verify = load_verify()
        if not verify:
            print("NOT_RUN: defina \"verify\" em .agents/ideias.json")
            return 1
        print(f"$ {verify}", flush=True)
        return subprocess.run(verify, shell=True, cwd=ROOT).returncode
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
