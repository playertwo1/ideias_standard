# AGENTS.md — Command

Regras comuns: as 7 do [template](../../template/AGENTS.md), sem alteração. Comece por `STATE.md`.
Skills do kit sem alteração: `planejar-feature`, `cuidar-da-execucao` (na execução), `auditar` (antes do review `PASS`) e `fechar-entrega` — em [.agents/skills/](../../template/.agents/skills/).

## Comandos
- Verificar tudo: `python .agents/ideias/guard.py verify` (roda `./gradlew check && pytest agent/`, definido em `.agents/ideias.json`)
- Rodar o agente local: `python -m agent --dev`

## Regras deste projeto
- Nenhum endpoint de controle exposto à internet; só rede local autenticada.
- Comando que altera o PC (abrir/encerrar app) só da allowlist e com confirmação no celular. Mexer na allowlist ou no pareamento é alto risco (skill `cuidar-da-execucao`, §4).
- Token de pareamento nunca aparece em tela, log ou evidência.

## Git
- Branch curta + PR revisado por outro agente; push na main só após review `PASS`.
