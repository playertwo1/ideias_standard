# ROADMAP — Ideias Standard

**Onde paramos:** [STATE.md](STATE.md) · **Evidência de base:** [docs/PESQUISA.md](docs/PESQUISA.md)

| Marco | Resultado verificável | Estado | Gate |
|---|---|---|---|
| v0.1 — Gold V5 | validadores, schemas, packs, goldify, sync | SUPERSEDED | tag `v0.1-gold-legacy` |
| v1.0 — Kit de documentos | template + exemplo + guia + checker, CI verde | DONE | testes e checker PASS |
| v1.1 — Piloto | kit usado em 1 projeto novo e 1 existente, atritos registrados | READY | ajustes só com evidência do uso |
| v1.5 — Alinhamento com fornecedores | skills, hooks nos 3 agentes, pontes, checker no projeto | DONE | 27 testes + checker PASS; hooks de Codex/Antigravity confirmados no piloto |
| v1.2 — Comparativo | 6–12 tarefas medidas (protocolo em PESQUISA §4) | BACKLOG | resultados descritivos publicados |

## Marco ativo — v1.1
| ID | Tarefa | Estado | Evidência exigida |
|---|---|---|---|
| v1.1-01 | Projeto novo criado com `init.py` v1.5 | READY | `check.py` PASS + hooks disparando em Claude, Codex e Antigravity + lista de atritos |
| v1.1-02 | Adoção em projeto existente | IN_PROGRESS | 1º caso passa no checker; atritos: `PRODUCT.md` (resolvido: nome alternativo), falta de `DESIGN.md` no kit (resolvido) |
| v1.1-03 | Guardrails no template — v1.2.0, hoje skills `cuidar-da-execucao` e `auditar` (v1.5) | REVIEW | uso registrado no próximo projeto (v1.1-01) |

## Ideias (não autorizadas até o piloto pedir)
| Ideia | Quando reavaliar |
|---|---|
| Pack por stack (Python, web, Android) | se dois projetos repetirem a mesma regra |
| Regras por caminho (`.claude/rules/` com `paths:`, `.agents/rules/`) | se um projeto tiver regra que só vale numa pasta |
| Pacote instalável (`uvx ideias-standard`) | se atualizar via `init.py --force` virar atrito no piloto |

## Critério para mudar o kit
Entra: resolve problema visto em uso real, é a solução mais simples e cabe em um lugar. Sai: ninguém usou em dois projetos ou duplica outro arquivo.

## Evolução inspirada no Semgrep

**Planejamento de 22/12/2026 · BACKLOG · nenhuma fase iniciada.** O piloto v1.1 continua ativo. Esta proposta não autoriza execução, não reserva versões e não substitui o comparativo v1.2. O objetivo é permitir que pessoas e agentes identifiquem, reproduzam e corrijam problemas do kit sem interpretar mensagens livres.

### Índice e sequência de aceite

| Fase | Prioridade | Resultado esperado | Aceite | Estado |
|---|---|---|---|---|
| [F0](#f0) | P0 | Referência do comportamento atual | CP0 | Não iniciada |
| [F1](#f1) | P0 | Diagnósticos identificáveis | CP1 | Não iniciada |
| [F2](#f2) | P0 | Casos declarativos por regra | CP2 | Não iniciada |
| [F3](#f3) | P0 | Diagnóstico da instalação | CP3 | Não iniciada |
| [F4](#f4) | P1 | Correções mecânicas reversíveis | CP4 | Não iniciada |
| [F5](#f5) | P1 | Comparação com passivo conhecido | CP5 | Não iniciada |
| [F6](#f6) | P1 | Perfis e exceções temporárias | CP6 | Não iniciada |
| [F7](#f7) | P2 | Análise estática opcional | CP7 | Não iniciada |
| [F8](#f8) | P2 | Evidências de entrega e anotações em PR | CP8 | Não iniciada |
| [F9](#f9) | P2 | Pacotes comprovados por tecnologia | CP9 | Não iniciada |

### Regras de decisão

- Antes de incorporar uma capacidade, registrar o atrito real, a alternativa mais simples e o resultado do piloto. Aplicar a exceção de compatibilidade com fornecedores prevista em [AGENTS.md](AGENTS.md). Se faltar evidência, manter a proposta em espera. Retirar duplicações e recursos sem uso em dois projetos.
- Preservar o núcleo local em Python com biblioteca padrão, sem servidor, IA, Semgrep ou linguagem de regras próprios obrigatórios. Manter AGENTS.md curto, skills sob demanda e uma fonte canônica por regra.
- Em futuras mudanças no template, atualizar exemplo e README juntos. Repetir os comandos de [verificação do projeto](AGENTS.md) e registrar revisão, plataforma, comando, resultado e limitações em cada aceite. Só marcar tarefas com evidência atual e anonimizada.
- PASS exige execução bem-sucedida. FAIL indica falha comprovada. NOT_RUN indica ausência de execução. Uma etapa obrigatória sem evidência impede declarar a entrega aprovada. Separar testes simulados, integração real e aceite humano.

Referências de desenho — [Semgrep](https://github.com/semgrep/semgrep), [testes de regras](https://github.com/semgrep/semgrep/blob/develop/cli/src/semgrep/test.py) e [saída JSON](https://github.com/semgrep/semgrep/blob/develop/cli/src/semgrep/formatter/json.py). Fixar a revisão consultada ao documentar decisões futuras.

### F0

**Referência inicial · P0 · CP0** — Pré-requisito de execução: autorização futura. Usar os dois cenários do piloto v1.1 sem publicar dados dos projetos.

- [ ] **F0.1** Registrar a revisão do kit, a versão instalada em cada piloto e as diferenças entre o roteiro v1.5 e o kit v1.6.0. Não atribuir resultados de uma versão à outra.
- [ ] **F0.2** Inventariar as verificações de [check.py](scripts/check.py), as decisões de [guard.py](template/.agents/ideias/guard.py) e os testes existentes. Mapear entradas, mensagens, nível, códigos de saída e formatos de resposta por agente.
- [ ] **F0.3** Preparar cópias descartáveis de projeto novo, existente e mínimo. Comparar caso limpo, link quebrado, placeholder, espelho divergente, configuração inválida e aviso isolado em texto, JSON e modo estrito.
- [ ] **F0.4** Medir tempo, falsos positivos, problemas omitidos e intervenções manuais. Separar a matriz de CI Windows/Ubuntu e Python 3.11–3.13 dos testes adicionais em macOS e dos disparos reais dos hooks.

**Aceite CP0** — Cada cenário tem entrada reproduzível, saída esperada, saída observada e lacunas explícitas. Registrar qual problema real justifica cada evolução. Nenhuma alteração de comportamento nesta fase.

### F1

**Identidade e localização dos diagnósticos · P0 · CP1** — Requer CP0. Permitir tratamento automático independente do idioma da mensagem.

- [ ] **F1.1** Conferir o catálogo candidato abaixo contra o inventário, incluindo regras ainda sem identificador. Definir responsável, gravidade padrão, possibilidade de correção e política de descontinuação. Nunca reutilizar um ID removido.
- [ ] **F1.2** Preservar result, root, fails, warns, findings, level e message. Acrescentar versão do formato, rule_id, file, line, suggestion e fixable. Usar caminho relativo, linha a partir de 1 e valor nulo quando não houver localização precisa.
- [ ] **F1.3** Derivar texto e JSON do mesmo diagnóstico. Manter ordem determinística, contagens e efeito de --strict. Preservar os contratos externos dos hooks de cada fornecedor.
- [ ] **F1.4** Comparar consumidores antigos e novos com saídas de CP0, incluindo caminhos Windows, acentos, arquivos ausentes e mensagens reformuladas.

| ID candidato | Ocorrência |
|---|---|
| IDEIAS-DOC-001 | Documento obrigatório ausente |
| IDEIAS-DOC-002 | Placeholder pendente |
| IDEIAS-STATE-001 | Estado desatualizado |
| IDEIAS-SKILL-001 | Skill inválida |
| IDEIAS-SKILL-002 | Espelhos divergentes |
| IDEIAS-LINK-001 | Link quebrado |
| IDEIAS-VERIFY-001 | Verificação não configurada |
| IDEIAS-GUARD-001 | Operação destrutiva |
| IDEIAS-GUARD-002 | Acesso a segredo |

**Aceite CP1** — Todo diagnóstico inventariado tem ID estável e inequívoco. Alterar a mensagem preserva o ID. Os consumidores anteriores continuam lendo a saída e os códigos de retorno permanecem compatíveis.

### F2

**Testes declarativos · P0 · CP2** — Requer CP1. Facilitar a inclusão de regressões em [tests](tests/) sem substituir testes específicos de integração ou desempenho.

- [ ] **F2.1** Definir casos JSON com nome, rule_id, entrada sintética, plataforma, agente e resultado esperado. Rejeitar IDs desconhecidos, nomes duplicados e expectativas inválidas.
- [ ] **F2.2** Associar a cada regra um caso que dispara e um controle legítimo. Para IDEIAS-GUARD-002, comparar leitura simulada de .env com .env.example e git status. Tratar comandos como dados, sem executá-los.
- [ ] **F2.3** Cobrir aspas, caminhos Windows e POSIX, formatos de resposta por agente, placeholders e localização. Preservar testes de desempenho, profundidade e entradas malformadas.
- [ ] **F2.4** Exibir por ID os casos ausentes, falhas de detecção e falsos positivos. Transformar regressões reais em exemplos mínimos anonimizados.

**Aceite CP2** — Todos os IDs ativos têm os dois tipos de caso ou justificativa revisada. Inverter uma expectativa em cópia descartável faz a suíte falhar identificando regra e caso. A suíte original continua passando.

### F3

**Diagnóstico de instalação · P0 · CP3** — Requer CP2. Propor python scripts/check.py . --doctor, em texto e JSON, com inspeção somente leitura.

- [ ] **F3.1** Comparar instalações completa, mínima, atualizada e personalizada. Verificar versão, documentos, pontes, skills, espelhos, checker, guard e configuração de verify.
- [ ] **F3.2** Para Claude, Codex e Antigravity/Gemini, separar arquivo presente, configuração válida, destino resolvido e disparo observado. Identificar componentes opcionais conforme o modo de instalação.
- [ ] **F3.3** Informar como reparar cada falha. Nunca executar verify ou comandos do repositório durante a inspeção. Registrar evidência de execução separadamente, vinculada à versão testada.
- [ ] **F3.4** No piloto confiável, confirmar os eventos reais, incluindo Stop do Codex e resposta de bloqueio do Antigravity. Manter NOT_RUN onde o agente estiver indisponível.

**Aceite CP3** — Detectar hook órfão, configuração inválida e espelho divergente sem modificar arquivos. O modo mínimo não gera alerta por ausência prevista. A presença de configuração nunca comprova execução.

### F4

**Correções mecânicas · P1 · CP4** — Requer CP3 e evidência de reparos manuais recorrentes.

- [ ] **F4.1** Definir a lista permitida de reparos. Considerar criação de pasta obrigatória, ponte CLAUDE.md ausente, sincronização a partir de .agents/skills e preenchimento de configuração mecânica inequívoca.
- [ ] **F4.2** Planejar --fix --dry-run para exibir diferenças, --fix para aplicar e --rule IDEIAS-SKILL-002 para restringir o escopo. Mostrar itens ignorados e motivo.
- [ ] **F4.3** Recusar destino externo, links que escapem da raiz, alterações concorrentes e conflitos com conteúdo personalizado. Prever restauração em falha parcial e preservar codificação e finais de linha.
- [ ] **F4.4** Reexecutar a verificação após aplicar. Exigir decisão humana para conteúdo do STATE, roadmap, autoria de evidências ou definição de comandos de teste.

**Aceite CP4** — Simulação deixa a árvore idêntica. A aplicação reproduz o plano, a segunda execução não gera diferenças e uma falha induzida permite restaurar o estado anterior. Nenhum teste ausente vira PASS.

### F5

**Passivo conhecido e regressões · P1 · CP5** — Requer CP1 e CP2, além de um projeto existente com passivo confirmado. Independente das correções automáticas.

- [ ] **F5.1** Definir --create-baseline para gerar uma referência revisável com versão do formato, revisão de origem, escopo e ocorrências. Não atualizar essa referência automaticamente na CI.
- [ ] **F5.2** Identificar ocorrências por ID, caminho relativo e contexto estável normalizado. Distinguir repetições no mesmo arquivo, evitar dados sensíveis e testar deslocamento de linhas, renomeação e colisões.
- [ ] **F5.3** Propor --baseline para comparar a varredura atual com a referência. Exibir anteriores, resolvidas, persistentes, novas e total atual. Exemplo sintético com 38 anteriores, 7 resolvidas e 2 novas resulta em 31 persistentes e 33 atuais.
- [ ] **F5.4** Aplicar a política de falha às novidades, mantendo o relatório completo e --strict. Rejeitar referência ausente, adulterada em relação à revisão aprovada ou incompatível. Não suprimir proteção crítica nem contar arquivo ilegível como problema resolvido.

**Aceite CP5** — Deslocar linhas preserva a identidade, duplicar uma ocorrência revela uma novidade e corrigir uma das cópias reduz o total corretamente. Uma falha nova reprova a comparação. Sem a opção, o checker conserva o comportamento integral.

### F6

**Perfis e exceções · P1 · CP6** — Requer CP1 e CP2. Validar a interação com CP5 quando a comparação estiver habilitada.

- [ ] **F6.1** Estender .agents/ideias.json de forma retrocompatível, preservando kit_version e verify. Definir perfis opcionais e mapa rules por ID com gravidade warn ou error. Carregar apenas dados declarativos.
- [ ] **F6.2** Definir precedência entre padrão, perfil, ajuste por regra e exceção por caminho. Explicar no relatório a política efetiva antes de comparar o passivo e aplicar --strict aos avisos ativos.
- [ ] **F6.3** Exigir rule_id, path relativo, reason e expires em cada exceção. Exemplo proposto: IDEIAS-LINK-001 em docs/legacy/** durante uma migração com vencimento explícito. Mostrar ocorrências dispensadas separadamente.
- [ ] **F6.4** Validar datas e limites de caminho. Rejeitar IDs desconhecidos, escopos externos, exceções vencidas e tentativas de enfraquecer proteções críticas. Em PR, comparar mudanças de política com a versão aprovada na base.

**Aceite CP6** — Configuração antiga mantém a saída de CP0. Uma exceção cobre apenas o ID, período e diretório previstos. Testes com data controlada demonstram o vencimento. Nenhum perfil desativa bloqueios críticos.

### F7

**Integração opcional com Semgrep · P2 · CP7** — Requer CP1, CP2 e demanda comprovada de análise estática. A adoção de perfis e baseline é opcional.

- [ ] **F7.1** Comparar a execução direta na CI com um adaptador local. Registrar custo, tempo, ruído e ganho sobre o lint existente. Preferir o caminho mais simples que permita consolidar evidências.
- [ ] **F7.2** Em piloto isolado, selecionar versão e regras revisadas, documentar licença, origem, exclusões, limites de tempo e tratamento de dados. Evitar downloads implícitos e envio de código ou telemetria sem autorização.
- [ ] **F7.3** Mapear a saída JSON para o formato de CP1 preservando ferramenta, versão, ID original, gravidade e localização. Separar achados de erros de execução, análise parcial e arquivos ignorados.
- [ ] **F7.4** Comparar casos sintéticos limpos e com ocorrência conhecida. Exercitar ferramenta ausente, timeout, JSON inválido e erro de configuração. Em execução solicitada, falha operacional deve ficar visível. Se a ferramenta não foi executada, registrar NOT_RUN.

**Aceite CP7** — O núcleo passa sem Semgrep instalado. A execução real do piloto detecta o caso conhecido e preserva o controle limpo. Se a execução direta já resolver o problema, documentar a decisão e dispensar o adaptador. Sem demanda, adiar F7 sem bloquear F8.

### F8

**Evidências e revisão de PR · P2 · CP8** — Requer CP1 e CP2. Consumir resultados de F3, F5 e F7 apenas quando disponíveis.

- [ ] **F8.1** Especificar relatório JSON versionado com revisão analisada, ambiente, comandos sanitizados, duração, códigos de saída, escopo, obrigatoriedade e referência aos artefatos. Omitir segredos, caminhos pessoais e conteúdo privado.
- [ ] **F8.2** Registrar separadamente documentação, skills, build, lint, testes unitários, integração, análise estática e validação humana. Identificar evidência simulada, real e humana. Vincular cada resultado à revisão correspondente.
- [ ] **F8.3** Definir agregação. Falha obrigatória produz FAIL. Sem falhas obrigatórias, qualquer obrigatório não executado mantém o resultado pendente como NOT_RUN. Só aprovar com todos os obrigatórios em PASS. Exibir opcionais ausentes sem inventar sucesso.
- [ ] **F8.4** Avaliar anotações nativas do GitHub Actions e SARIF conforme compatibilidade do repositório. Vincular ID, arquivo e linha à PR, agrupar duplicatas e resumir ocorrências sem localização. Preservar relatório local sem GitHub.
- [ ] **F8.5** Em piloto autorizado, comparar o resumo local, o artefato da CI e as anotações da mesma revisão. Evitar publicar comentários repetidos ou dados do ambiente.

**Aceite CP8** — Exercitar aprovação completa, falha obrigatória, integração ausente, opcional ausente e evidência de revisão antiga. Um build verde com integração obrigatória não executada permanece NOT_RUN. Só declarar a integração com PR comprovada após observação real.

### F9

**Pacotes por tecnologia · P2 · CP9** — Requer CP2, CP8 e a mesma necessidade observada em dois projetos por regra. Exigir CP7 somente para regras que dependam de Semgrep.

- [ ] **F9.1** Registrar os casos reais, o custo de manutenção e a cobertura dos verificadores nativos. Descartar a proposta quando uma configuração existente resolver o mesmo problema.
- [ ] **F9.2** Escolher o menor piloto elegível entre os candidatos abaixo. Definir escopo por caminho, ferramenta, versões suportadas, responsável, instalação opcional e forma de remoção.
- [ ] **F9.3** Incluir exemplos positivos e negativos, documentação da correção e integração com o relatório. Medir tempo adicional e falsos positivos por projeto contra CP0.
- [ ] **F9.4** Validar ativação explícita em projeto misto e desativação sem resíduos. Decidir por pacote se deve entrar, permanecer experimental ou ser retirado, registrando evidências.

| Candidato | Hipóteses a validar |
|---|---|
| Android | APIs obsoletas, logs sensíveis e uso incorreto do ciclo de vida |
| Flutter | Contexto após operação assíncrona e recursos sem liberação |
| Python | Tratamento inadequado de exceções e chamadas inseguras |
| Web | Uso inadequado de APIs e tratamento de conteúdo |
| Rust | Uso de unwrap() em caminhos críticos |
| Agentes | Configurações inconsistentes, permissões inadequadas e hooks ausentes |

**Aceite CP9** — Cada regra aceita tem evidência em dois projetos, exemplos reproduzíveis e benefício frente à ferramenta nativa. Nenhum pacote altera projetos que não o habilitaram. Se nenhum candidato cumprir os critérios, registrar a decisão e manter o núcleo sem pacotes.
