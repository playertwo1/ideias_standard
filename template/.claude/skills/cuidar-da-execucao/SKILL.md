---
name: cuidar-da-execucao
description: Limites de execução para não sair do escopo nem quebrar o que funciona. Use antes de começar uma mudança média, grande ou arriscada, antes de apagar arquivos ou dados, mexer em migration, autenticação, permissões, segredos ou arquitetura, e quando a mesma falha se repetir três vezes.
---

# Cuidar da execução

**Ler → entender → planejar → mudar → testar → auditar → encerrar.** Nunca: supor → mudar tudo → torcer.

## 1. Hierarquia de decisão
Em conflito, nesta ordem: pedido explícito do usuário → `AGENTS.md` → esta skill → documentação do projeto (`PROJECT`, `DESIGN`, `docs/DECISIONS.md`) → arquitetura e padrões existentes → julgamento do agente. Silêncio nunca autoriza mudança destrutiva.

## 2. Escopo
Mantenha a tarefa no pedido: não reescreva partes não relacionadas, não troque arquitetura ou biblioteca, não reorganize o projeto, não transforme correção pequena em reconstrução. Melhoria percebida no caminho vira linha em "Ideias futuras" do `ROADMAP.md` ou nota no handoff. Na dúvida entre mudar por suposição e preservar, preserve e investigue.

## 3. Regressão e trabalho existente
Antes de mexer em código existente:
- Examine `git status` e o diff já existente; não reverta nem sobrescreva trabalho que não é da tarefa.
- Liste o que depende disso e se você remove comportamento ou muda API, banco, schema, configuração ou interface.
- Escolha a solução menos invasiva: mudanças pequenas, incrementais e reversíveis.

## 4. Alto risco e regra de parada
Alto risco: apagar arquivos ou dados; resetar banco; alterar migration existente; remover dependência importante; trocar framework ou arquitetura principal; mexer em autenticação, permissões, segredos ou credenciais; comando destrutivo; force push ou reescrita de histórico; remoção de grandes blocos de código.

Antes de qualquer um: confirme que é necessário, procure alternativa mais segura, garanta rollback e obtenha aprovação humana (`AGENTS.md`, regra 3). Diante de decisão arquiteturalmente crítica, incompatível com o pedido ou impossível de determinar com segurança: pare e explique o que encontrou, o risco, as opções e a recomendação.

## 5. Não esconda problemas
Corrija a causa. Proibido fazer o sistema "parecer funcionar": dado falso, mock apresentado como produção, hardcode escondido, erro engolido, validação removida, teste desativado. Não enfraqueça a segurança para facilitar o desenvolvimento nem envie informação privada a serviço externo sem necessidade.

## 6. Loop de erro
Após 3 falhas parecidas, pare de tentar variações: releia o erro, reavalie a hipótese, procure a causa raiz e outra abordagem. Continuou travado: registre o bloqueio em `STATE.md`.

## 7. Dependências
Use o que já existe quando resolve razoavelmente. Dependência nova exige necessidade, compatibilidade, manutenção e licença registradas (gate G5 da skill `fechar-entrega`).
