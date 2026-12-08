---
name: fechar-entrega
description: Gates para fechar uma tarefa, um marco ou uma release com evidência. Use ao declarar algo pronto, ao fechar um marco do ROADMAP, antes de publicar ou fazer deploy, e quando precisar dos gates G1–G8 e V1–V5.
---

# Fechar entrega — tarefa, marco e release

Fonte única dos gates. Copie os itens aplicáveis para a review (`docs/reviews/<ID>.md`, modelo na skill `auditar`): `[x]` com comando e resultado de agora, `[-]` com o motivo quando não se aplica, `NOT_RUN` quando não executou (nunca conta como aprovado).

O resultado técnico (`PASS` / `FAIL` / `NOT_RUN`) é separado do aceite de produto (`APPROVED` / `CHANGES_REQUIRED` / `PENDING_HUMAN`). Teste verde não fecha marco sozinho.

## 1. Gate técnico
- [ ] G1–G3 Testes, lint/format e tipos/build passam: `python .agents/ideias/guard.py verify` (roda o `verify` de `.agents/ideias.json`).
- [ ] G4 Diff revisado: sem segredo, dado pessoal real, banco, backup ou artefato gerado; sem mudança fora do pedido.
- [ ] G5 Dependência nova justificada e com licença compatível (registrar avisos exigidos).
- [ ] G6 Migração de dados: backup antes, verificação de integridade depois, rollback descrito.
- [ ] G7 Bug corrigido ganhou teste de regressão quando viável.
- [ ] G8 `STATE.md` e `ROADMAP.md` atualizados e coerentes com o código; `python .agents/ideias/check.py .` passa.

## 2. Regras do projeto (invariantes)
- [ ] As "Regras deste projeto" do `AGENTS.md` continuam valendo.

## 3. Entrega visual (se houver UI)
- [ ] V1 Capturas reais nas larguras-alvo do `DESIGN.md`, sem overflow nem texto sobreposto.
- [ ] V2 Estados vazios, carregando, erro e dados longos conferidos.
- [ ] V3 Teclado, foco visível, rótulos e contraste; estado indicado por texto/ícone além da cor.
- [ ] V4 Conforme `DESIGN.md` (tokens, composição e componentes) e a referência visual aprovada; diferenças registradas no `DESIGN.md` com motivo.
- [ ] V5 Aceite visual humano do que foi mostrado (data + link).

## 4. Fechamento e publicação
1. Gates acima registrados na review.
2. Revisão independente quando o risco for alto, com a skill `auditar` (outro agente ou pessoa; `AUDIT RESULT` registrado na review).
3. Aceite humano exigido registrado com data.
4. Marco sai do `ROADMAP.md` (linha em "Entregues" + texto em `docs/arquivo/`); `STATE.md` aponta a próxima ação.
5. Commit só com arquivos do marco; push conforme `AGENTS.md`; depois confira que o commit está no remoto.
6. Falhou algum passo: registre o bloqueio em `STATE.md` e não declare concluído.
