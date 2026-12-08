# AGENTS.md — {{nome do projeto}}

Comece por `STATE.md`. Procedimentos estão em skills, carregadas sob demanda: `planejar-feature`, `cuidar-da-execucao`, `auditar`, `fechar-entrega`.

## Comandos
- Instalar: `{{comando}}`
- Rodar: `{{comando}}`
- Verificar tudo (lint, tipos, testes, build): `python .agents/ideias/guard.py verify` — o comando fica em `.agents/ideias.json` (`verify`); o hook de fim o roda quando há mudança.
- Conferir os documentos do kit: `python .agents/ideias/check.py .`

## Regras
1. Registre o teste que rodou e o resultado. Não executado é `NOT_RUN`, nunca `PASS`. Não altere teste para esconder bug.
2. Marque `DONE` só com critérios de aceite cumpridos e evidência de agora. Resposta "feito" da IA não é evidência.
3. Pare e peça aprovação humana antes de: excluir, ação irreversível, deploy/produção, gasto, segredo, dado pessoal, permissão ou decisão de produto. Explique o risco, as opções e a recomendação.
4. Não versione nem escreva em log ou evidência senha, token, chave ou dado pessoal real.
5. Plano e código divergiram: registre a diferença em `STATE.md`.
6. Ao encerrar sessão relevante, atualize `STATE.md` com o que mudou, testes, bloqueios e **uma** próxima ação.
7. `STATE.md` e `ROADMAP.md` valem mais que a memória pessoal do agente; em conflito, corrija a memória.

## Regras deste projeto
- {{regra permanente que o agente não descobre lendo o código: identidade canônica, política de dados, fronteira com outro sistema, armadilha conhecida}}

## Git
- {{fluxo: ex. commits direto na main / branch + PR; quando pode fazer push}}
