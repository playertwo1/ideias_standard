# Changelog

## 1.6.0 — 2026-12-18
Endurecimento do guard e do init, com diagnósticos melhores. Sem quebra de compatibilidade.
- **`guard.py`:** parser recursivo de segmentos de shell que desembrulha wrappers (#10); tokens de shell para as checagens de env e git (#4); validação de `ideias.json` e das flags da CLI (#7).
- **`init.py`:** CLI mais rígida, leitura UTF-8 e upgrade do kit por `--force` (#5); adaptação de template conforme o modo (#9); baixa a tag `v1.6.0`.
- **`check.py`:** diagnósticos por linha (#9); `markdown_files` poda diretórios ignorados com `os.walk` (#6).
- **CI:** gates de Ruff e Mypy, com as correções estáticas apontadas por eles (#8).

## 1.5.0 — 2026-12-08
Alinhamento com Claude Code, Codex e Antigravity/Gemini. Decisões em `docs/questionario/2026-12-08-v1-5-alinhamento.md`; fontes R29–R37 em `docs/PESQUISA.md`.
- **Skills no lugar de docs de procedimento:** `docs/WATCHDOG.md` → skill `cuidar-da-execucao`; `docs/AUDIT.md` (+ modelo `REVIEW`) → `auditar`; `docs/RELEASE_CHECKLIST.md` → `fechar-entrega`; `docs/templates/FEATURE` e `EXECUTION_PLAN` → `planejar-feature`. Fonte em `.agents/skills/` (Codex, Antigravity), espelho idêntico em `.claude/skills/` (Claude Code).
- **Hooks nos três agentes:** `.agents/ideias/guard.py` (só biblioteca padrão), ligado por `.claude/settings.json`, `.codex/hooks.json` + `.codex/rules/ideias.rules` e `.agents/hooks.json`. Bloqueia ler `.env*`, force push, `reset --hard` e `clean -f`; no fim, roda o `verify` de `.agents/ideias.json` se houve mudança.
- **`template/AGENTS.md` enxuto:** 10 → 7 regras em forma direta; saem o mapa de arquivos e as regras genéricas (ler pouco, separar fato de hipótese, menor mudança — esta foi para `cuidar-da-execucao`). Nova regra: `STATE.md` vale mais que a memória pessoal do agente.
- **Pontes:** `.gemini/settings.json` faz o Gemini CLI ler `AGENTS.md`; `CLAUDE.local.md` e `.claude/settings.local.json` no `.gitignore`.
- **`init.py`:** baixa a tag `v1.5.0` (não a `main`); copia o checker para `.agents/ideias/check.py`; grava `kit_version`; `--minimal`; `--force` atualiza checker e versão sem sobrescrever o resto; usa `python` nos hooks no Windows.
- **`check.py`:** links relativos quebrados, `STATE.md` mais antigo que o último commit, `CLAUDE.md` com regras próprias, skills (`name` = pasta, `description` ≤ 1024, espelho idêntico), `verify` vazio, `--json`.
- **Repositório:** exceção na regra 4 do `AGENTS.md` para compatibilidade com padrão de fornecedor; CI também em Windows; testes 13 → 27.
- **Quebra:** projetos que linkam `docs/WATCHDOG.md`, `docs/AUDIT.md`, `docs/RELEASE_CHECKLIST.md` ou `docs/templates/` precisam apontar para as skills (o checker acusa os links).

## 1.4.0 — 2026-11-11
Corte de redundância (uma regra em um só lugar), sem capacidade nova.
- `template/docs/WATCHDOG.md`: 10 seções → 7; saiu o que repetia as regras 2, 3, 7 e 9 do `AGENTS.md` (4,4 → 2,8 KB). "Alto risco" passou de §5 para §4.
- `template/docs/AUDIT.md`: "Caça a atalhos" fundida em "Diff" (as listas se repetiam); nota de origem fica só neste changelog.
- `template/README.md`: tabela de documentos trocada por ponteiro para o mapa do `AGENTS.md`.
- `README.md`: 12,4 → 3 KB. Saíram prompts (ficam no `GUIA` §5), adoção (`GUIA` §7), lista do checker e resumo de severidades que divergia do `AUDIT.md`.
- `scripts/init.py`: `--force` só adiciona o que falta e nunca sobrescreve (antes sobrescrevia `README.md`, `AGENTS.md` etc. do projeto existente, e `--no-design` apagava um `DESIGN.md` existente).
- `PROJECT.md`: removida a divergência "script de criação fora do MVP".

## 1.3.0 — 2026-11-02
- `scripts/init.py`: inicializador do kit em Python puro (sem dependências externas). Cria novo projeto, copia os arquivos do template, substitui o nome do projeto e oferece flag `--no-design` para projetos sem interface.
- Execução remota em uma linha (sem clonar o repositório) via PowerShell (`irm ... | python -`) e Unix (`curl -sSL ... | python3 -`).
- Habilitado como repositório template oficial no GitHub (`gh repo create meu-projeto --template playertwo1/ideias_standard`).
- Testes unitários para o `init.py` em `tests/test_init.py`.
- Limpeza e prune de todas as branches remotas órfãs de agentes.

## 1.2.0 — 2026-10-17
- `template/docs/WATCHDOG.md`: guardião de execução (hierarquia de decisão, escopo e anti-drift, proteção contra regressão, ações de alto risco, loop de erro, regra de parada). Lido antes de mudança média, grande ou arriscada.
- `template/docs/AUDIT.md`: auditoria final independente (escopo, diff, regressão, qualidade, segurança, caça a atalhos) com severidade CRITICAL/HIGH/MEDIUM/LOW e `AUDIT RESULT: PASS | FAIL` registrado na review.
- Origem: repositório [playertwo1/guardrail](https://github.com/playertwo1/guardrail) (`WATCHDOG.md`, `AUDIT.md`, `AGENTS_GUARDRAILS.md`, commit `5bf7008`), adaptado ao kit: verificação, git e segurança apontam para `RELEASE_CHECKLIST` e `AGENTS.md` em vez de se repetirem; o bloco `AGENTS_GUARDRAILS.md` virou ajustes nas regras 3, 4 e 7 do `template/AGENTS.md` (as 10 regras continuam 10).
- `template/AGENTS.md`, `README.md`, `RELEASE_CHECKLIST` e `templates/REVIEW.md` apontam para os dois arquivos; `GUIA` (papéis, prompt de auditoria, adoção), `examples/command/AGENTS.md` e o `AGENTS.md` deste repositório também.
- Teste novo garante que o template entrega `WATCHDOG.md` e `AUDIT.md` sem marcadores e referenciados no `AGENTS.md`.

## 1.1.0 — 2026-10-11
- `template/DESIGN.md`: a cara do app (tokens de cor, tipografia, forma e componentes no frontmatter + overview, layout, estados e do's/don'ts), compatível com o formato usado pelo Impeccable. Exemplo preenchido em `examples/command/DESIGN.md`.
- `check.py` aceita nomes alternativos (`PRODUCT.md` no lugar de `PROJECT.md`) e confere `DESIGN.md` quando existe. Primeiro atrito do piloto (projeto existente).
- AGENTS, RELEASE_CHECKLIST (V4), GUIA e READMEs apontam para o `DESIGN.md`.

## 1.0.0 — 2026-10-11
- Kit de documentos substitui o Gold V5: `template/` com `PROJECT`, `ROADMAP`, `STATE`, `AGENTS`, `CLAUDE`, `DECISIONS`, `RELEASE_CHECKLIST` e os modelos `FEATURE`, `EXECUTION_PLAN` e `REVIEW`.
- `docs/GUIA.md` (passo a passo, estados, papéis, prompts, adoção) e `docs/PESQUISA.md` (evidências R01–R28, protocolo comparativo), a partir do manual multi-IA v2.
- `scripts/check.py` reescrito, só biblioteca padrão; exemplo preenchido em `examples/command/`.
- Removidos: schemas, lock, manifests, packs, profiles, bundles, adapters, workflows, goldify, sync, fixtures, skills, evidências de auditoria e contratos (`STANDARD`, `PROJECT_GUIDE`, `PROJECT_STATE`, `CLI_CONTRACT`, `VALIDATION_CONTRACT`, `VERSIONING`, `INVARIANTS`, `COMPATIBILITY`, `REFERENCE_MATRIX`). Motivo: nenhum projeto real usava lock, manifest ou packs, e o template entregue era quase vazio.
- Tudo preservado na tag `v0.1-gold-legacy`. Ideias mantidas: contexto progressivo, disciplina de tokens, Builder/Auditor, prova antes de expandir e preservação do trabalho local na adoção.

## 0.1.0-draft — 2026-09-14 a 2026-10-10
Gold V0–V5 (S0–S8, F0–F5). Detalhes na tag `v0.1-gold-legacy`.
