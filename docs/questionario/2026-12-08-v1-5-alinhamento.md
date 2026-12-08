# v1.5 — alinhamento com Claude Code, Codex e Antigravity
Status: concluído · Início: 2026-12-08 · Sessões: 2026-12-08
Objetivo: o kit gerar projetos que Claude Code, Codex e Antigravity/Gemini leem e obedecem nativamente (contexto curto, skills sob demanda, bloqueios por mecanismo), sem perder a regra "uma regra em um só lugar".
Por quê: "trazer o repositório para uma ideal mais moderna e alinhada com os modelos novos de IA", a partir das críticas da revisão de 2026-12-08.
Fora de escopo: dependências fora da biblioteca padrão do Python; integração com fornecedores além de Claude, Codex e Antigravity/Gemini.
Combinado: ~6 perguntas · ritmo normal · implementar direto na `main`, sem branch de teste.

## Contexto
- Claude Code lê skills só em `.claude/skills/`; `AGENTS.md` só sem `CLAUDE.md`; recomenda `@AGENTS.md` no Windows; CLAUDE.md < 200 linhas; "se tem de acontecer sempre, hook ou deny rule" — fonte: https://code.claude.com/docs/en/skills, /memory, /best-practices
- Codex: `.agents/skills/`; hooks em `.codex/hooks.json`; rules Starlark em `.codex/rules/*.rules` (experimental); camada `.codex/` só vale em projeto confiável — fonte: https://developers.openai.com/codex/skills.md, learn.chatgpt.com/docs/hooks, learn.chatgpt.com/docs/agent-configuration/rules
- Antigravity: lê `AGENTS.md`, `GEMINI.md`, `.agents/{rules,skills,hooks.json}`; workflows viraram skills; hooks.json com formato próprio (decision `deny`) — fonte: https://antigravity.google/docs/customization-discovery/, /docs/hooks/
- Agent Skills: `name` = nome da pasta (a-z0-9-, ≤64), `description` ≤1024 — fonte: https://agentskills.io/specification
- Evidência: arquivo de contexto não muda acerto (REALM 2026, arXiv 2607.27250) mas reduz tempo 28,6% e tokens 16,6% (arXiv 2601.20404); redação condicional é menos seguida (arXiv 2611.04367); obediência cai ao longo da sessão (arXiv 2605.10039).
- Regra 4 do `AGENTS.md` do repositório exige prova em projeto real antes de nova capacidade — fonte: AGENTS.md

## Decisões
### D1 - Fazer a v1.5 agora, direto na main
- Pergunta: não feita (pedido explícito: "vamos já colocar tudo em 1.5 sem branch de teste")
- Decisão: implementar a v1.5 nesta sessão, commits direto na `main`. Exceção à regra 4: alinhamento com padrão de fornecedor não exige piloto.
- Por quê: os fornecedores já convergiram (AGENTS.md, Agent Skills, hooks); esperar o piloto atrasa compatibilidade, não capacidade.
- Descartado: esperar o piloto v1.1 (trava o alinhamento); branch de teste (usuário recusou).

### D2 - Bloqueios por mecanismo nos três agentes
- Pergunta: Até onde o kit deve impor as regras críticas (não ler .env, não dar force push, não encerrar sem rodar a verificação)?
- Decisão: um script de hook em Python puro no template, chamado por `.claude/settings.json`, `.codex/hooks.json` (+ `.codex/rules/`) e `.agents/hooks.json`.
- Por quê: o kit se diz independente de fornecedor; texto é seguido cada vez menos ao longo da sessão.
- Descartado: só Claude (Codex e Antigravity ficariam só no texto); opcional via `--hooks` (quem não souber fica sem proteção).

### D3 - Ajustes técnicos decididos por Claude
- Pergunta: não feita
- Decisão: `check.py` ganha links relativos quebrados, `STATE.md` desatualizado, sincronia das skills e `--json`; CI também em `windows-latest`; `CLAUDE.local.md` no `.gitignore`; regras reescritas em forma direta (não condicional); `PESQUISA.md` ganha as fontes de Contexto.
- Por quê: decorrem das críticas e da evidência, são reversíveis.
- Descartado: nenhuma alternativa sensata.
- Decidido por: Claude, padrão (vete se errado)

### D4 - Procedimentos viram skills (fonte única)
- Pergunta: Onde o texto de WATCHDOG, AUDIT e checklist de release deve morar, sabendo que Claude lê `.claude/skills/` e Codex/Antigravity `.agents/skills/`?
- Decisão: o texto vai para `.agents/skills/<nome>/SKILL.md` e sai de `docs/`; o `init.py` gera cópia idêntica em `.claude/skills/`; o `check.py` acusa divergência.
- Por quê: carrega só quando útil, no formato padrão, com uma fonte única.
- Descartado: docs + skill ponteiro (dois saltos, dois arquivos); só `.agents/skills/` (Claude não enxerga).
- Status: substituída por D13

### D5 - Quatro skills no template
- Pergunta: Quais skills a v1.5 deve trazer no template?
- Decisão: `auditar` (AUDIT), `cuidar-da-execucao` (WATCHDOG), `fechar-entrega` (RELEASE_CHECKLIST), `planejar-feature` (FEATURE + EXECUTION_PLAN como arquivos da skill).
- Por quê: são todos procedimentos usados só em parte das tarefas.
- Descartado: manter algum como documento em `docs/`.

### D6 - Destino do modelo REVIEW e de docs/templates
- Pergunta: não feita
- Decisão: `REVIEW.md` vira arquivo da skill `auditar` (a auditoria escreve a review); `docs/templates/` deixa de existir; `docs/DECISIONS.md` fica (não é procedimento).
- Por quê: decorre de D4/D5.
- Descartado: manter `docs/templates/` só com REVIEW (pasta para um arquivo).
- Decidido por: Claude, padrão (vete se errado)

### D7 - AGENTS.md do template enxuto, 7 regras
- Pergunta: Quanto cortar do AGENTS.md do template?
- Decisão: saem as regras genéricas 1–3 e o mapa de arquivos; ficam comandos, "comece por STATE.md", lista das skills, 7 regras em forma direta (NOT_RUN, DONE com evidência, aprovação humana, segredos, divergência, STATE no fim da sessão, STATE vence memória do agente), regras do projeto e Git.
- Por quê: orientação Anthropic/OpenAI ("só o que o agente não descobre lendo o repo") e ganho de tokens medido (arXiv 2601.20404).
- Descartado: mínimo com 3 regras (dado pessoal e divergência ficariam só em skill); manter as 10 (paga tokens com conselho genérico).

### D8 - init cria tudo por padrão, com --minimal
- Pergunta: O que o init.py deve criar por padrão num projeto novo?
- Decisão: padrão = documentos + skills + bloqueios + pontes; `--minimal` cria só os 4 documentos obrigatórios + pontes.
- Por quê: proteção e skills sem depender de lembrar flag; coerente com D2.
- Descartado: mínimo com `--full` (sem skills por omissão); perguntar no terminal (quebra `curl | python` e uso por agentes).

### D9 - Checker no projeto e versão fixa
- Pergunta: Como o projeto criado deve receber e se manter atualizado com o kit?
- Decisão: o `init.py` copia `check.py` e o hook para dentro do projeto, baixa a tag `v<VERSION>` (não a `main`) e grava a versão do kit no projeto. Atualizar = rodar `init --force` de novo.
- Por quê: o projeto se verifica sozinho e na própria CI, sem conta nova.
- Descartado: pacote no PyPI (conta e publicação pública, exige uv); manter como está (sem versão fixa nem checagem na CI do projeto).

### D10 - Tag e ponte do Gemini CLI
- Pergunta: não feita
- Decisão: criar a tag `v1.5.0` no push (hoje só existe `v0.1-gold-legacy`; D9 depende dela). Gemini CLI recebe `.gemini/settings.json` com `context.fileName: ["AGENTS.md"]`, não um `GEMINI.md` (o Antigravity lê `AGENTS.md` e `GEMINI.md`, e um GEMINI.md que importa AGENTS.md carregaria duas vezes).
- Por quê: decorre de D9; evita duplicar contexto.
- Descartado: `GEMINI.md` com `@AGENTS.md`.
- Decidido por: Claude, padrão (vete se errado)

### D11 - Hook de fim roda a verificação
- Pergunta: Quando o agente tenta encerrar a tarefa, o que o hook de fim deve fazer?
- Decisão: se há arquivo alterado no git, roda o comando `verify` de `.agents/ideias.json`; falhou, o agente não encerra e recebe o erro. Sem comando configurado, não faz nada.
- Por quê: torna `NOT_RUN` impossível de esconder.
- Descartado: só cobrar `STATE.md` (não prova teste); os dois (interrupção demais); sem hook de fim (volta a depender do texto).

### D12 - O que o hook de comando bloqueia e trava anti-loop
- Pergunta: não feita
- Decisão: antes de comando/leitura, bloqueia: leitura de `.env*` (exceto `.env.example`), `git push --force|-f|--force-with-lease`, `git reset --hard`, `git clean -f…`. No fim, se o agente já foi barrado uma vez nesta parada (`stop_hook_active` no Claude) ou após 3 falhas seguidas, deixa encerrar e manda registrar o bloqueio no `STATE.md`. `.agents/ideias.json` guarda `kit_version` e `verify` (fonte única, D9/D11).
- Por quê: lista curta de irreversíveis comuns; evita loop infinito de parada.
- Descartado: bloquear `rm -rf` genérico (muitos falsos positivos em builds).
- Decidido por: Claude, padrão (vete se errado)

### D13 - Espelho das skills fica no template (revisa D4, 2026-12-08)
- Fato novo: durante a implementação, gerar `.claude/skills/` só no `init.py` deixaria sem skills quem copia o `template/` à mão ou usa o template do GitHub.
- Pergunta: não feita
- Decisão: `template/.claude/skills/` é cópia idêntica de `template/.agents/skills/`, versionada; a fonte de edição é `.agents/skills/` (regra 8 do `AGENTS.md` do repositório) e o `check.py` reprova divergência.
- Por quê: funciona em todo modo de adoção, sem perder a fonte única.
- Descartado: gerar a cópia só no `init.py`.
- Decidido por: Claude, padrão (vete se errado)

## Riscos
- Formatos de hook mudam entre versões (rules do Codex são experimentais; Antigravity sem exemplo oficial de deny) — sinal de alerta: hook não dispara no teste manual de cada agente.
- Codex ignora `.codex/` em projeto não confiável — sinal de alerta: usuário não marcou o projeto como trusted.
- Hook de fim lento em suíte grande — sinal de alerta: usuário esvazia o `verify`.

## Em aberto
- Teste real dos hooks no Codex e no Antigravity · bloqueia: não · decidir quando: piloto v1.1-01 · depende de: uso real

## Próximos passos
- Implementar a v1.5 na `main` (confirmado em 2026-12-08), testes + checker, commit, push e tag `v1.5.0`.
- Piloto v1.1-01 com a v1.5, testando os hooks nos três agentes.
