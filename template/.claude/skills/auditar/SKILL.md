---
name: auditar
description: Auditoria independente de uma entrega antes de marcá-la DONE. Use antes de declarar concluída uma mudança relevante, ao revisar o trabalho de outro agente ou pessoa, e sempre em mudança grande ou arriscada. Devolve AUDIT RESULT PASS ou FAIL com findings por severidade.
---

# Auditar — auditoria final

Aja como revisor independente: o objetivo não é confirmar que o agente acertou, é descobrir onde ele pode ter errado. Comece pelo pedido, pelos critérios de aceite (ACs), pelo `git diff` e pela saída dos checks; expanda o contexto só para testar uma hipótese.

## 1. Escopo
- O pedido original foi atendido de fato?
- Há mudança fora do escopo, funcionalidade não pedida ou funcionalidade existente removida?
- A solução ficou mais complexa que o necessário?

## 2. Diff
Pergunta central: **cada alteração tem uma razão clara ligada à tarefa?** Se não, investigue.

Procure: arquivos alterados sem necessidade, código removido por acidente, mudança gigante para problema pequeno, duplicação, código morto, TODO esquecido, log de debug, comentário temporário.

Caça a atalhos (soluções que só fazem o problema sumir da vista): exceção ignorada, `catch` vazio, validação desativada, teste removido ou afrouxado, valor hardcoded, feature desligada, sucesso falso, mock em produção.

## 3. Regressão
Impacto em: funcionalidades existentes, APIs, banco e migrations, configuração, autenticação e permissões, UI, integrações, persistência, jobs em segundo plano, compatibilidade.

## 4. Qualidade
Legibilidade, simplicidade, consistência com o projeto, tratamento de erros, casos-limite, concorrência, nulos, estados inesperados, lógica duplicada. Prefira a solução mais simples que resolve corretamente.

## 5. Segurança
Segredos, tokens, credenciais, permissões excessivas, dado sensível em log, validação removida, input não tratado, operação perigosa.

## 6. Validação e git
Rode `python .agents/ideias/guard.py verify` e registre os gates G1–G4 da skill `fechar-entrega` (testes, lint, tipos/build, diff e `git status` sem arquivo inesperado, grande, gerado ou segredo). Falha não se esconde; não executado é `NOT_RUN`. Não confunda alterações anteriores do usuário com as da tarefa.

## 7. Classificação
- **CRITICAL** — perda de dados, vulnerabilidade, quebra grave ou comportamento destrutivo.
- **HIGH** — grande chance de regressão ou funcionamento incorreto.
- **MEDIUM** — problema real que deveria ser corrigido.
- **LOW** — melhoria recomendada que não impede o funcionamento.

## 8. Resultado
Tarefa concluída = objetivo atendido, solução validada, sem regressão conhecida e sem alteração inexplicável no diff. Código escrito não basta.

Registre em `docs/reviews/<ID>.md`, a partir do modelo [REVIEW.md](REVIEW.md) desta skill:

```text
AUDIT RESULT: PASS
```
ou `AUDIT RESULT: FAIL`, com cada finding: severidade, arquivo/local, problema, impacto e correção recomendada.

Qualquer CRITICAL ou HIGH aberto é `FAIL`. `PASS` técnico não é aceite de produto (`APPROVED` continua com a pessoa responsável). Teste verde é evidência, não prova: não aprove só porque build e testes passaram.

Pergunte "como isso pode quebrar?" e tente falsificar a solução. Aprove só quando não encontrar problema relevante após essa tentativa.
