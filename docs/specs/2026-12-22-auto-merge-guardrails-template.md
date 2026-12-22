# C4 — feat(ci): incluir workflow reutilizável de guardrails de auto-merge (bloqueio 0-checks e paths sensíveis)

> Rascunho de especificação. Esta PR altera apenas documentação. Implementação, build de aplicativo, validação em dispositivo e publicação não foram executados.

## Contexto / Oportunidade
Hoje você replicou o commit ci: exigir todos os testes verdes antes do auto-merge [skip ci] em 21 repositórios. Centralizar essa regra no template ideias_standard (inspirado no mergecrew/docs/guardrails.md) com deny-list de paths sensíveis (.github/, package.json/lockfiles, chaves) e exigência mínima de checks impede drift entre projetos.
## Critérios de Aceite
Workflow testado via workflow_dispatch simulando 0 checks, draft e edição em .github/.

## Limites adicionais

Não instalar em outros repositórios, não alterar proteções e não mesclar PR real nos testes. O guardrail só reporta elegibilidade; não recebe permissão de merge.

## Validação da implementação futura

Negar se zero checks válidos no SHA atual, rascunho, check pendente/falho ou caminho sensível (.github/, manifests, lockfiles, arquivos de chaves), e se faltar aprovação exigida. Em dúvida ou erro de leitura, negar. Testar por dispatch com dados simulados e nenhum efeito de escrita.

Registrar comandos, versões e PASS / FAIL / NOT RUN. Publicar artefato versionado e changelog somente quando o escopo funcional e os testes aplicáveis estiverem concluídos, pelo processo de release do projeto.
