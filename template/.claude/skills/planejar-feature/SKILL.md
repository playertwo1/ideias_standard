---
name: planejar-feature
description: Escreve a spec de uma feature (comportamento, contrato, critérios de aceite) e, se preciso, um plano de execução autocontido. Use antes de implementar uma feature média ou maior, uma integração ou uma refatoração grande; correção simples não precisa.
---

# Planejar feature

1. Leia `PROJECT.md` (ou `PRODUCT.md`), a seção ativa do `ROADMAP.md` e `STATE.md`. Examine só o código relevante.
2. Copie [FEATURE.md](FEATURE.md) para `docs/features/<ID>-<nome>.md` e preencha: comportamento em Dado/Quando/Então, pré e pós-condições, erros, não objetivos e AC-01, AC-02… Cada AC é verificável por comando, teste ou observação.
3. Mudança grande, longa ou arriscada: copie também [EXECUTION_PLAN.md](EXECUTION_PLAN.md) para `docs/plans/<AAAA-MM-DD>-<ID>.md`. O plano é autocontido: outro agente retoma só com ele, sem a conversa. Atualize "Progresso" e "Surpresas e desvios" durante a execução.
4. Pontos que só a pessoa responsável decide (escopo, trade-off, o que é sucesso) viram pergunta antes de implementar; não os resolva por suposição.
5. Registre a feature no `ROADMAP.md` (ID, prioridade, dependência, evidência exigida). Não implemente nesta skill.
