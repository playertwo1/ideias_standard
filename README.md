<p align="center">
  <img src="assets/banner.svg" alt="Ideias Standard" width="100%">
</p>

# Ideias Standard

Esqueleto de projeto para pessoas e agentes de IA (Claude Code, Codex, Antigravity/Gemini…): visão, roadmap, ponto de retomada e regras curtas no `AGENTS.md`, procedimentos como skills carregadas sob demanda, bloqueios por hook e um verificador sem dependências.

Princípios: menos contexto, mais sinal · o que não pode falhar é mecanismo, não texto · primeiro provar, depois padronizar · `NOT_RUN` não é `PASS`.

## Início rápido

```bash
# Linux / macOS
curl -sSL https://raw.githubusercontent.com/playertwo1/ideias_standard/v1.6.0/scripts/init.py | python3 - meu-projeto
```
```powershell
# Windows (PowerShell)
irm https://raw.githubusercontent.com/playertwo1/ideias_standard/v1.6.0/scripts/init.py | python - meu-projeto
```

Com o repositório clonado: `python scripts/init.py ../meu-projeto [--name "Nome"] [--minimal] [--with-design] [--force]`. O init baixa a versão fixa do kit (tag), não a `main`. `DESIGN.md` é opcional e entra com `--with-design` (`--no-design` segue aceito por compatibilidade). `--force` aceita pasta não vazia, só adiciona o que falta e nunca sobrescreve arquivo do projeto; serve também para atualizar o kit (renova `check.py`, `guard.py` e a `kit_version`). `--minimal` cria os documentos obrigatórios, as pontes, o checker, `.agents/ideias/guard.py` e `.agents/ideias.json` (sem skills nem hooks).

## O que o projeto recebe (`template/`)

| Arquivo | Papel | Quem lê |
|---|---|---|
| `AGENTS.md` | comandos e 7 regras | todos os agentes, sempre |
| `CLAUDE.md` (`@AGENTS.md`), `.gemini/settings.json` | pontes: Claude Code e Gemini CLI leem o mesmo `AGENTS.md` | Claude, Gemini CLI |
| `STATE.md` · `ROADMAP.md` · `PROJECT.md` | onde paramos · marcos · problema e MVP | início de sessão / ao planejar |
| `DESIGN.md` | cara do app (opcional) | antes de mexer em tela |
| `.agents/skills/` (espelho em `.claude/skills/`) | `planejar-feature`, `cuidar-da-execucao`, `auditar`, `fechar-entrega` | sob demanda (só nome e descrição até precisar) |
| `.claude/settings.json`, `.codex/hooks.json` + `.codex/rules/`, `.agents/hooks.json` | ligam o hook `.agents/ideias/guard.py` nos três agentes | executados, não lidos |
| `.agents/ideias.json` | `verify` (comando que prova que está pronto) e `kit_version` | hook de fim e checker |
| `.agents/ideias/check.py` | o verificador, dentro do projeto | você e a CI do projeto |
| `docs/DECISIONS.md` | decisões caras de desfazer | ao decidir |

O projeto funciona só com `AGENTS`, `STATE`, `ROADMAP`, `PROJECT`, pontes, checker, `.agents/ideias/guard.py` e `.agents/ideias.json` (`--minimal`); skills, hooks e `DESIGN.md` (`--with-design`) entram quando trazem valor.

### O que o hook garante
- **Antes de comando ou leitura:** bloqueia ler `.env*` (exceto `.env.example`), `git push --force`, `git reset --hard` e `git clean -f`.
- **Ao encerrar:** se há mudança no git e `verify` está definido, roda a verificação; falhou, o agente não encerra e recebe o erro (com trava para não prender o agente em loop).
- Codex só aplica `.codex/` em projeto marcado como confiável. Hooks de Codex e Antigravity seguem a documentação oficial e ainda serão confirmados no piloto ([ROADMAP.md](ROADMAP.md)).

## Ciclo

<p align="center">
  <img src="assets/workflow.svg" alt="Início → alinhamento → definição → execução → verificação → retomada" width="100%">
</p>

Passo a passo, papéis, prompts prontos e adoção em projeto existente: [docs/GUIA.md](docs/GUIA.md).

## Verificar

```bash
python .agents/ideias/check.py . [--strict] [--json]     # dentro do projeto
python scripts/check.py <projeto> [--strict] [--json]    # a partir deste repositório
```

Confere arquivos obrigatórios, marcadores de chaves duplas não preenchidos, "Próxima ação" e data do `STATE.md`, tamanho do `AGENTS.md`, `CLAUDE.md` só com `@AGENTS.md`, `.env` no `.gitignore`, `verify` definido, skills válidas (`name` = pasta, `description` até 1024) e espelhadas, e links relativos quebrados. `--strict` reprova também nos avisos; `--json` serve a agentes e CI.

## Mais

- [docs/GUIA.md](docs/GUIA.md) — como usar. [docs/PESQUISA.md](docs/PESQUISA.md) — evidências e fontes oficiais.
- [examples/command/](examples/command/) — exemplo preenchido.
- Contribuir: uma regra só entra depois de provada em projeto real, exceto compatibilidade com padrão de fornecedor ([AGENTS.md](AGENTS.md)). Testar: `python -m unittest discover -s tests -v` e `python scripts/check.py template --template --strict`.
