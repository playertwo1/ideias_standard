# feat(hooks): adicionar guardrails dead-end-registry e protect-tests ao conjunto verify-before-retry

**C2 · ideias_standard · 24/12/2026**

## Escopo
- Estender o conjunto verify-before-retry de `5cac481` sem substituir o hook atual. `protect-tests` bloqueia remoção, comentário, skip/xfail ou enfraquecimento de testes para simular CI verde. Fornecer diagnóstico acionável; mudanças intencionais de testes seguem revisão normal.
- `dead-end-registry` avisa quando uma abordagem já tentada e revertida é reutilizada. Registrar em formato documentado o contexto, motivo e alternativa, sem logs sensíveis. Não bloquear propostas apenas parecidas.
## Fora de escopo
- Sem instalar em outros repositórios, alterar ferramentas de CI, fundir PRs ou baixar/executar hooks de terceiros.
## Aceite
- Testes unitários com diff sintético: exclusão, comentário, skip/xfail bloqueados; edição legítima preservada; aviso reproduzível para uma tentativa revertida, sem falso alerta em caso não relacionado. Validar que verify-before-retry continua funcionando. Entrega de template/CLI, sem APK/EXE fictício.

## Entrega
- Antes de editar, verificar o estado atual na branch principal e ler a orientação existente no repo. Mapear arquivos, evitar duplicar mudanças já presentes e executar testes, lint e build pertinentes.
- Documentar comandos, SHA, versões e PASS / FAIL / NOT RUN. Para mudança funcional com APK/EXE, manter identidade/assinatura existentes, incrementar a versão e documentar o changelog; não publicar binário sem as validações requeridas.

Esta PR contém somente a especificação. Implementação, testes, build e release: NOT RUN nesta etapa.
