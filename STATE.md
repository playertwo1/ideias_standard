# STATE — ponto de retomada

**Atualizado:** 2026-12-18 · **Marco ativo:** v1.1 — Piloto · **Estado:** READY

## O que funciona hoje (confirmado no código)
- `template/` com documentos, 4 skills (`.agents/skills/` + espelho `.claude/skills/`), hook `.agents/ideias/guard.py` ligado em Claude, Codex e Antigravity, e pontes (`CLAUDE.md`, `.gemini/settings.json`).
- `scripts/init.py` baixa a tag `v1.5.0`, copia o checker para o projeto, grava `kit_version`; `--minimal`, `--no-design`, `--force` (atualiza `check.py`, `guard.py` e `kit_version` sem sobrescrever arquivos do projeto, com erros categorizados e acionáveis).
- `scripts/check.py`: CLI via `argparse` (rejeita flags desconhecidas, suporta `-h`/`--help`), leitura segura UTF-8 sem traceback em arquivos inválidos/ilegíveis, saída de texto alinhada com `--strict` e `--json`, arquivos, marcadores, `STATE.md`, `CLAUDE.md`, skills e espelho, `verify`, links quebrados.
- CI em Ubuntu e Windows, Python 3.11–3.13, com gates de `ruff`, `mypy`, `unittest` e `check.py --strict`.

## Última atividade
- 2026-12-18: adicionado `pyproject.toml` (Ruff + Mypy, alvo Python 3.11), corrigidos todos os achados de lint/tipagem e handler inalcançável de `json.JSONDecodeError` em `scripts/init.py`, e ativados `ruff check .` e `mypy . template/.agents/ideias/guard.py` no CI.
- 2026-12-18: endurecimento de `template/.agents/ideias/guard.py` (validação de `.agents/ideias.json` para UTF-8, JSON inválido, raiz não-objeto, `verify` não-string e erro de leitura em `verify` e `stop` com limite de retentativas; `hasattr` em `reconfigure`; suporte a `-h`/`--help` com saída `0`) e novos testes em `tests/test_guard.py`.
- 2026-12-18: `markdown_files` em `scripts/check.py` migrado de `Path.rglob` para `os.walk` com poda in-place de `SKIP_DIRS`, com testes de poda e ordenação em `tests/test_check.py`.
- 2026-12-17: endurecimento de `scripts/check.py` e `scripts/init.py` (parsing via `argparse`, `--strict` coerente no texto e JSON, leitura segura de arquivos UTF-8/OSError, `--force` atualizando `check.py` e `guard.py`, falha explícita em `.agents/ideias.json` inválido e erros categorizados).
- 2026-12-17: `template/.agents/ideias/guard.py` atualizado com tokenização shell e parsing de subcomandos/flags do `git`, além de novos testes em `tests/test_guard.py`.
- v1.5.0 (2026-12-08): alinhamento com Claude Code, Codex e Antigravity/Gemini; decisões em `docs/questionario/2026-12-08-v1-5-alinhamento.md`.
- Testes: `python -m unittest discover -s tests -v` → PASS (45); `check.py` em `examples/command --strict`, `template --template --strict` e `. --strict` → PASS.
- Hooks: lógica testada por unidade (bloqueios e hook de fim). Disparo real dentro de Claude Code, Codex e Antigravity → NOT_RUN.

## Próxima ação
- v1.1-01 — criar o próximo projeto com `init.py` v1.5 e confirmar que o hook dispara em Claude Code, Codex (projeto confiável) e Antigravity; registrar atritos no `ROADMAP.md`.

## Bloqueios e aprovações humanas
- Nenhum.

## Divergências entre roadmap e implementação
- Formato de bloqueio do Antigravity (`{"decision":"deny"}` no stdout) e o evento Stop do Codex seguem a documentação, sem exemplo oficial completo; confirmar no piloto.
