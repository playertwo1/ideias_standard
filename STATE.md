# STATE — ponto de retomada

**Atualizado:** 2026-12-17 · **Marco ativo:** v1.1 — Piloto · **Estado:** READY

## O que funciona hoje (confirmado no código)
- `template/` com documentos, 4 skills (`.agents/skills/` + espelho `.claude/skills/`), hook `.agents/ideias/guard.py` ligado em Claude, Codex e Antigravity, e pontes (`CLAUDE.md`, `.gemini/settings.json`).
- `scripts/init.py` baixa a tag `v1.5.0`, copia o checker para o projeto, grava `kit_version`; `--minimal`, `--no-design`, `--force` (atualiza sem sobrescrever).
- `scripts/check.py`: arquivos, marcadores, `STATE.md`, `CLAUDE.md`, skills e espelho, `verify`, links quebrados, `--json`.
- CI em Ubuntu e Windows, Python 3.11–3.13.

## Última atividade
- 2026-12-17: `template/.agents/ideias/guard.py` atualizado com tokenização shell e parsing de subcomandos/flags do `git`, além de novos testes em `tests/test_guard.py`.
- v1.5.0 (2026-12-08): alinhamento com Claude Code, Codex e Antigravity/Gemini; decisões em `docs/questionario/2026-12-08-v1-5-alinhamento.md`.
- Testes: `python -m unittest discover -s tests -v` → PASS (28); `check.py` em `examples/command --strict`, `template --template --strict` e `. --strict` → PASS.
- Hooks: lógica testada por unidade (bloqueios e hook de fim). Disparo real dentro de Claude Code, Codex e Antigravity → NOT_RUN.

## Próxima ação
- v1.1-01 — criar o próximo projeto com `init.py` v1.5 e confirmar que o hook dispara em Claude Code, Codex (projeto confiável) e Antigravity; registrar atritos no `ROADMAP.md`.

## Bloqueios e aprovações humanas
- Nenhum.

## Divergências entre roadmap e implementação
- Formato de bloqueio do Antigravity (`{"decision":"deny"}` no stdout) e o evento Stop do Codex seguem a documentação, sem exemplo oficial completo; confirmar no piloto.
