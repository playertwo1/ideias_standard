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
