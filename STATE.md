# STATE — ponto de retomada

**Atualizado:** 2026-12-24 · **Marco ativo:** v1.1 — Piloto · **Estado:** READY

## O que funciona hoje (confirmado no código)
- `template/` com documentos, 4 skills (`.agents/skills/` + espelho `.claude/skills/`), hook `.agents/ideias/guard.py` ligado em Claude, Codex e Antigravity, e pontes (`CLAUDE.md`, `.gemini/settings.json`).
- `scripts/init.py` baixa a tag `v1.6.0`, copia o checker para o projeto, grava `kit_version`; `DESIGN.md` opt-in (`--with-design`, mantendo `--no-design` por compatibilidade), preenche a data ISO no `STATE.md`, adapta `AGENTS.md`/`ROADMAP.md` em `--minimal`, lista dinamicamente todos os arquivos com placeholders pendentes no próximo passo, imprime comando de `check.py` sensível ao destino (com `shlex.quote`), omite a instrução de `"verify"` quando já configurado, rejeita arquivos regulares como destino, mescla de forma não destrutiva configs JSON de agentes no `--force` (`.claude/settings.json`, `.codex/hooks.json`, `.agents/hooks.json`, `.gemini/settings.json`) e mantém `--force` com erros categorizados.
- `scripts/check.py`: CLI via `argparse` (rejeita flags desconhecidas, suporta `-h`/`--help`), leitura segura UTF-8 sem traceback em arquivos inválidos/ilegíveis, saída de texto alinhada com `--strict` e `--json`, números de linha exatos nos placeholders, validação de sintaxe e fiação dos configs de hooks e `.gemini/settings.json`, aviso de `verify` sensível à fiação real do hook `Stop`, arquivos, `STATE.md`, `CLAUDE.md`, skills e espelho, links quebrados.
- CI em Ubuntu e Windows, Python 3.11–3.13, com job `lint` dedicado em cache (`ruff` + `mypy==2.4.1`), concorrência para PRs, timeouts, `fail-fast: false` e gates de `unittest` e `check.py --strict`.

## Última atividade
- 2026-12-24: consolidados CI/CD (job `lint` dedicado com cache pip, `concurrency`, `timeout-minutes`, `fail-fast: false` e `mypy==2.4.1` fixado no CI e `.pre-commit-config.yaml`), mesclagem JSON não destrutiva em `scripts/init.py --force` + validação de sintaxe/fiação de hooks e Gemini em `scripts/check.py` (com atualização de `docs/GUIA.md`), e limpeza segura do contador de falhas do stop-hook em `template/.agents/ideias/guard.py` em árvore limpa, timeout e `verify` manual bem-sucedido.
- 2026-12-23: `template/.agents/ideias/guard.py` agora executa `load_verify()`/`run_verify()` antes de aplicar o limite `MAX_STOP_FAILURES` no hook de fim (eliminando falsos `FAIL` após correção), alinha `VERIFY_TIMEOUT_SECONDS = 540` abaixo dos 600s dos hooks e decompõe o parser shell em `_ShellScanner` com helpers compartilhados; `scripts/init.py --force` passou a reconhecer `PRODUCT.md` como alias de `PROJECT.md` (adaptando links do `ROADMAP.md` e skill `planejar-feature`), e `scripts/check.py` emite `WARN` quando ambos existem.
- 2026-12-22: `scripts/check.py` passou a validar que o campo `"verify"` em `.agents/ideias.json` é `str`, emitindo `FAIL` para valores não-string nos modos padrão e `--template` (alinhado com `guard.py`), com novos testes em `tests/test_check.py`.
- 2026-12-22: `scripts/init.py` agora rejeita arquivos regulares como destino com `ValueError` (inclusive no `--force`), imprime o comando de `check.py` adaptado ao destino com `shlex.quote` e omite o lembrete de `"verify"` quando já definido em `.agents/ideias.json`, com cobertura em `tests/test_init.py`.
- 2026-12-21: `template/.agents/ideias/guard.py` passou a bloquear o builtin POSIX `.` em `_command_name`/`READER_COMMANDS` (excluindo `"."` de `READERS`) e adicionou detecção linear de dot-source (`FALLBACK_DOT_SOURCE`) e redirecionamentos de entrada `<`/`<>` (`FALLBACK_INPUT_REDIR`) em `_check_command_fallback`, com regressões e testes de tempo em `tests/test_guard.py`.
- 2026-12-19: `template/.agents/ideias/guard.py` teve as regexes de fallback com curingas (`ENV_IN_COMMAND` e `DANGEROUS`) substituídas por divisão em segmentos (`[|;&\n]`) e casamento linear por token em `_check_command_fallback`, eliminando backtracking superlinear O(N^2)/O(N^3) com novos testes de paridade, precedência e tempo em `tests/test_guard.py`.
- 2026-12-19: `template/.agents/ideias/guard.py` migrado para parser estruturado de segmentos (`ShellSegment` com `argv` e `input_redirs` separados), fechando bypasses de redirecionamento compacto/inicial, opções POSIX `-c` (como `--`, `-e`, `-x`, `-o`) e `env -S`/`--split-string`, com regressões em `tests/test_guard.py`.
- 2026-12-18: `template/.agents/ideias/guard.py` evoluído para parser recursivo de segmentos shell (subshells `(...)`, grupos `{ ... }`, substituições `$(...)` e crases com limite de profundidade e fail-closed, remoção iterativa de palavras-chave/wrappers, shells aninhados e normalização de prefixos de caminho em leitores), com cobertura em `tests/test_guard.py`.
- 2026-12-18: adaptação por modo em `scripts/init.py` (`DESIGN.md` opt-in com `--with-design`, substituição da data ISO, adaptação de `AGENTS.md`/`ROADMAP.md` no `--minimal`, próximo passo dinâmico e help atualizado) e diagnósticos com números de linha + aviso de `verify` sensível a hooks em `scripts/check.py`.
- 2026-12-18: adicionado `pyproject.toml` (Ruff + Mypy, alvo Python 3.11), corrigidos todos os achados de lint/tipagem e handler inalcançável de `json.JSONDecodeError` em `scripts/init.py`, e ativados `ruff check .` e `mypy . template/.agents/ideias/guard.py` no CI.
- 2026-12-18: endurecimento de `template/.agents/ideias/guard.py` (validação de `.agents/ideias.json` para UTF-8, JSON inválido, raiz não-objeto, `verify` não-string e erro de leitura em `verify` e `stop` com limite de retentativas; `hasattr` em `reconfigure`; suporte a `-h`/`--help` com saída `0`) e novos testes em `tests/test_guard.py`.
- 2026-12-18: `markdown_files` em `scripts/check.py` migrado de `Path.rglob` para `os.walk` com poda in-place de `SKIP_DIRS`, com testes de poda e ordenação em `tests/test_check.py`.
- 2026-12-17: endurecimento de `scripts/check.py` e `scripts/init.py` (parsing via `argparse`, `--strict` coerente no texto e JSON, leitura segura de arquivos UTF-8/OSError, `--force` atualizando `check.py` e `guard.py`, falha explícita em `.agents/ideias.json` inválido e erros categorizados).
- 2026-12-17: `template/.agents/ideias/guard.py` atualizado com tokenização shell e parsing de subcomandos/flags do `git`, além de novos testes em `tests/test_guard.py`.
- v1.6.0 (2026-12-18): endurecimento do guard (parser de segmentos de shell, validação de config e flags), adaptação de template por modo, diagnósticos por linha no checker e gates Ruff/Mypy no CI; ver CHANGELOG.
- v1.5.0 (2026-12-08): alinhamento com Claude Code, Codex e Antigravity/Gemini; decisões em `docs/questionario/2026-12-08-v1-5-alinhamento.md`.
- Testes: `python -m unittest discover -s tests -v` → PASS (77); `check.py` em `examples/command --strict`, `template --template --strict` e `. --strict` → PASS.
- Hooks: lógica testada por unidade (bloqueios e hook de fim). Disparo real dentro de Claude Code, Codex e Antigravity → NOT_RUN.

## Próxima ação
- v1.1-01 — criar o próximo projeto com `init.py` v1.5 e confirmar que o hook dispara em Claude Code, Codex (projeto confiável) e Antigravity; registrar atritos no `ROADMAP.md`.

## Bloqueios e aprovações humanas
- Nenhum.

## Divergências entre roadmap e implementação
- Formato de bloqueio do Antigravity (`{"decision":"deny"}` no stdout) e o evento Stop do Codex seguem a documentação, sem exemplo oficial completo; confirmar no piloto.
