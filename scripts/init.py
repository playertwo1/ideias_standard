#!/usr/bin/env python3
"""Inicializa (ou atualiza) um projeto com o template do Ideias Standard.

Uso:
  python scripts/init.py <destino> [--name "Nome do Projeto"] [--minimal] [--no-design] [--force]

Execução remota direta (sem clonar; baixa a versão fixa do kit, não a main):
  curl -sSL https://raw.githubusercontent.com/playertwo1/ideias_standard/v1.5.0/scripts/init.py | python3 - meu-projeto
  irm https://raw.githubusercontent.com/playertwo1/ideias_standard/v1.5.0/scripts/init.py | python - meu-projeto
"""
import io
import json
import os
import sys
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

KIT_VERSION = "1.5.0"  # igual ao arquivo VERSION (conferido nos testes)
REPO_ZIP_URL = f"https://github.com/playertwo1/ideias_standard/archive/refs/tags/v{KIT_VERSION}.zip"
CHECKER_DEST = ".agents/ideias/check.py"
CONFIG = ".agents/ideias.json"
# --minimal: documentos obrigatórios, pontes de contexto, checker e o executor do verify (sem skills nem hooks).
MINIMAL = {"README.md", "AGENTS.md", "CLAUDE.md", "PROJECT.md", "ROADMAP.md", "STATE.md",
           ".gitignore", ".editorconfig", ".gemini/settings.json", CHECKER_DEST, CONFIG, ".agents/ideias/guard.py"}
HOOK_CONFIGS = {".claude/settings.json", ".codex/hooks.json", ".agents/hooks.json"}


def find_local_repo() -> Path | None:
    try:
        if "__file__" in globals() and __file__ and not __file__.startswith("<"):
            p = Path(__file__).resolve().parent.parent
            if (p / "template").is_dir() and (p / "scripts" / "check.py").is_file():
                return p
    except Exception:
        pass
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
        top = names[0].split("/", 1)[0] + "/"
        for member in names:
            if member.endswith("/") or not wanted(member):
                continue
            if member.startswith(top + "template/"):
                yield member[len(top + "template/"):], zf.read(member)
            elif member == top + "scripts/check.py":
                yield CHECKER_DEST, zf.read(member)


def adapt(rel: str, data: bytes, project_name: bytes) -> bytes:
    if rel.endswith(".md"):
        data = data.replace("{{nome do projeto}}".encode("utf-8"), project_name)
    if rel in HOOK_CONFIGS and os.name == "nt":
        data = data.replace(b'"python3 ', b'"python ')  # no Windows o interpretador é `python`
    return data


def stamp_version(path: Path) -> None:
    """Atualiza kit_version num .agents/ideias.json existente, preservando o resto (ex.: verify)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if data.get("kit_version") != KIT_VERSION:
        data["kit_version"] = KIT_VERSION
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def init_project(dest: Path, name: str | None = None, no_design: bool = False, force: bool = False,
                 minimal: bool = False) -> list[str]:
    """Cria os arquivos do template em dest. Nunca sobrescreve: devolve os que já existiam e foram mantidos."""
    if dest.exists() and any(dest.iterdir()) and not force:
        raise ValueError(f"pasta de destino não está vazia: {dest}. Use --force para adicionar só os arquivos que faltam.")

    dest.mkdir(parents=True, exist_ok=True)
    project_name = (name or dest.resolve().name).encode("utf-8")
    repo = find_local_repo()
    kept = []
    for rel, data in local_files(repo) if repo else remote_files():
        if (no_design and rel == "DESIGN.md") or (minimal and rel not in MINIMAL):
            continue
        target = dest / rel
        if target.exists():
            if rel == CONFIG:
                stamp_version(target)
            elif rel == CHECKER_DEST:
                target.write_bytes(data)  # o checker é do kit, não do projeto: sempre atualiza
                continue
            kept.append(rel)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(adapt(rel, data, project_name))
    return kept


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    import argparse

    parser = argparse.ArgumentParser(
        description="Inicializa (ou atualiza com --force) um projeto com o template do Ideias Standard.",
        prog="init.py",
    )
    parser.add_argument("dest", type=Path, help="Caminho da pasta do projeto")
    parser.add_argument("--name", type=str, default=None, help="Nome do projeto (padrão: nome da pasta)")
    parser.add_argument("--minimal", action="store_true", help="Só documentos obrigatórios, pontes e checker (sem skills nem hooks)")
    parser.add_argument("--no-design", action="store_true", help="Não incluir DESIGN.md (projetos sem interface)")
    parser.add_argument("--force", action="store_true", help="Permite destino não vazio; arquivos existentes são mantidos")

    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code != 0 else 0

    try:
        kept = init_project(args.dest, name=args.name, no_design=args.no_design, force=args.force, minimal=args.minimal)
    except Exception as err:
        print(f"erro: {err}", file=sys.stderr)
        return 1

    print(f"PASS: projeto inicializado em {args.dest.resolve()} (kit {KIT_VERSION})")
    for rel in kept:
        print(f"mantido (já existia): {rel}")
    print("Próximo passo: preencha PROJECT.md, AGENTS.md e STATE.md, defina \"verify\" em .agents/ideias.json"
          " e confira com: python .agents/ideias/check.py .")
    if not args.minimal:
        print("Codex: marque o projeto como confiável para valerem .codex/hooks.json e .codex/rules/.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
