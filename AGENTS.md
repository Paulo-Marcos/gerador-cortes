# AGENTS.md

**Fonte única de instruções para agentes de IA neste repositório** — Claude, Codex, Cursor, Cline, Copilot e afins. O `CLAUDE.md` só importa este arquivo (`@AGENTS.md`). Curto de propósito: o detalhe mora em `docs/` e é lido quando o assunto aparece.

> Regra de ouro: **confira no código antes de escrever.** Este documento já afirmou que a fila de render era SQLite e que o n8n era o caminho da IA — nenhum dos dois era verdade.

## O projeto

**CutCut / CortadorLive** transforma lives do YouTube em cortes prontos: baixa → transcreve → a IA propõe cortes → o operador aprova → metadados e capa → render → publica (YouTube, TikTok, Instagram) e gera shorts. Roda localmente, só no Windows (ADR-0008), com um banco e uma pasta por **canal**. Domínio: [`docs/dominio/`](docs/dominio/) — [glossário](docs/dominio/glossario.md) e [regras RN-xx](docs/dominio/regras-de-negocio.md); ao tocar numa regra catalogada, cite a RN na docstring.

## Como rodar

`.\dev.ps1` sobe backend (8000), frontend (4300) e o worker de render. Sem `dev.ports.local.ps1` é o **modo PRD**: frontend compilado (`bin/frontend_prd.py`), sem Vite e sem Remotion Studio, que sobe sob demanda com `.\studio.ps1`. Com ele é o **modo DEV**: Vite com recarregamento e Studio (3200), em outras portas. `-Modo dev|prod` força. **A PROD mora em `C:\PRD\gerador-cortes`, nas mesmas portas padrão: nunca a derrube.** Instalação: [`docs/SETUP.md`](docs/SETUP.md).

**Servidor que você sobe, você derruba (D-1304).** Num worktree, suba servidor pelo registro, que guarda o PID em `.guia/servidores/`: `backend\.venv\Scripts\python bin\servidores.py subir --nome vite --porta 4391 -- npm run dev -- --port 4391` (rode de `frontend/`). **Ao concluir a tarefa, encerre tudo o que iniciou** com `.\stop-dev.ps1` (ou `python bin/servidores.py parar --varrer`), que só toca processos deste checkout, e só declare pronto com a saída 0: "nenhuma porta deste checkout ficou escutando".

## Arquitetura

- **Backend** (FastAPI, Python 3.11+): `routers/` (só HTTP) → `services/` (orquestração) → `domain/` (regras puras: sem FastAPI, SQLAlchemy, HTTP nem `models`) e `infrastructure/` (mundo externo). SQLite assíncrono (WAL), um banco por canal. Fronteiras verificadas pelo import-linter (`backend/pyproject.toml`).
- **Erros:** service e domínio levantam `ErroDeDominio` (`domain/compartilhado/erros.py`); um tratador global escolhe o status. Router não traduz erro.
- **IA:** pela assinatura do operador, sem chave: Claude CLI e Antigravity CLI (`agy -p`), mais o modo manual e a API do Gemini (imagem da capa). As skills editoriais são **por canal, no banco** (tela de Canais).
- **Frontend** (React 19 + Vite 6 + TanStack Query): páginas em `frontend/src/features/`; fronteiras entre pastas pelo ESLint. O visual segue [`docs/design/`](docs/design/README.md) (ADR-0019): tokens `--cc-*` em três temas (Ardósia, Névoa, Cinza 18%); o destaque aponta a decisão que é do operador.
- **Renderer** (`video-renderer/`, Remotion): a fila é **de arquivos** (`req_<id>.json` → `res_<id>.json`), contrato em `video-renderer/protocol/`. A cena tem uma definição só (zod em `video-renderer/src/schema.ts`). **Overlay é ProRes 4444, obrigatório**; filtergraph com fonte infinita precisa de limite.
- **Contrato HTTP:** `backend/openapi.json`; mudança intencional: `ATUALIZAR_OPENAPI=1 pytest tests/test_contrato_openapi_d664.py`.
- **Ciclos de vida** com dono no domínio (`domain/projeto/ciclo_projeto.py`, `domain/corte/ciclo_corte.py`). Schema evolui no boot (`app/migrations/`): coluna nova se declara no modelo; o resto vira migration versionada.

## Configuração

- Segredos no `backend/.env` (o agente não o lê: deny list em `.claude/settings.json`). Configuração e customização **no banco, por canal, editáveis na tela** ([ADR-0012](docs/adr/0012-onde-vive-cada-configuracao.md)).
- `instance/` tem layout vigiado: arquivo solto na raiz trava o boot.
- **Cascata de layout é PARCIAL** (RN-10): chave ausente é a herança; normalize na leitura, nunca materialize ao gravar.

## Regras de produto

- "Gerar com IA" dispara sozinho no gesto do fluxo, sem modal, e nunca sobrescreve texto já gerado (a capa é a exceção).
- Vocabulário do domínio igual em código, banco e tela. Função nova é **verbo em português** (D-718).

## Skills

Por pasta, as rules em `.claude/rules/` e `.agents/rules/` trazem o essencial do escopo e valem sem skill. As skills de desenvolvimento são globais (repositório `my-skills`); no projeto ficam só as do app, no banco.

| Pasta | Principal | Também |
|---|---|---|
| `backend/**` | `clean-architecture-guardian`, `clean-code-review` | `domain-driven-design` (estratégico) |
| `frontend/**` | `react-frontend-engineer` | `ux-usability`, `react-best-practices` |
| `video-renderer/**` | `remotion-best-practices` | `react-best-practices` |

Por etapa (D-1268): o mesmo padrão no PC e na nuvem, sem depender do Guia.

| Etapa | Skill |
|---|---|
| Implementar e revisar a qualidade | as da pasta, na tabela acima |
| Commit | `conventional-commit-gitmoji` |
| Fechar a entrega | `delivery-report` |
| Auditar antes do merge | `pr-audit` (Dependabot: `pr-bump`), por uma subagente de contexto limpo, em Opus; `security-audit` em fronteira sensível |
| Publicar | `release` (`bin\release.ps1`) |
| Fechou com retrabalho | `kaizen` |

Na nuvem, as skills globais chegam pela conta do claude.ai: o `my-skills` é privado e este repositório é público, então nunca as copie para cá.

## Fluxo de entrega, travas e commit

Detalhe em [`docs/processo-de-trabalho.md`](docs/processo-de-trabalho.md). O essencial:

- **Nada entra na `main` sem PR.** Toda implementação nasce num worktree próprio, numa branch `d-NNN-slug` a partir da `origin/main`; vai por PR, o CI roda (`CI ok` + travas), a aprovação passa **sempre** pela `pr-audit` (`pr-bump` no Dependabot) e o merge é squash, com o ok do Paulo. **Lote:** com outro merge na frente, o PR aprovado entra na hora no lote em formação, sem esperar os próximos: um commit por PR, *rebase and merge*, auditoria só do que chega; nunca um PR em desenvolvimento nem o da release. O check `Auditoria registrada` só fica verde com o relatório comentado no PR com o SHA auditado (D-838). **Sessão na nuvem** (piloto D-1268): a demanda é o número do GitHub (`#N`, nunca `D-<N>`), na branch que a nuvem criar; a própria sessão chama uma subagente de contexto limpo, em Opus, para auditar (D-1311); nunca faz merge. Conflito se resolve na branch (rebase), antes da aprovação. PR não é release: a release é quando o lote usado na PROD está bom.
- **Antes de editar, `python bin/check-lock.py check <arquivo>`.** Travado: os testes existentes (`testes-sao-contrato`, D-925), a configuração da coleta de testes (`coleta-dos-testes`, D-1241), os workflows (`fluxos-do-github`, D-1242) e o próprio Lock Check (`regras-das-travas`, D-1227). Não edite, apague, mova nem recrie sem autorização explícita do dono. Arquivo novo é livre, menos `conftest.py`, config do pytest e workflow. O commit leva `[unlock:<id>] motivo: ...` para cada trava tocada.
- Commit: `<emoji> <tipo>(<D-NNN>): <descrição imperativa>`, em português, um por funcionalidade; tabela de tipos no documento acima. **Na nuvem, o escopo é a área** (`🐛 fix(fila): ...`), nunca um `D-NNN`: o squash acrescenta o ` (#N)` (no lote, quem monta o escreve).
- Na árvore principal, que outras sessões também usam: commit **com pathspec**, nunca `git add -A` nem `git stash`; confira a HEAD antes de commitar índice montado à mão.

## Portão de qualidade

Detalhe e o que fazer quando uma catraca reprova: [`docs/qualidade.md`](docs/qualidade.md). O ship roda `python bin/portao.py`, que confere só o que o PR pode ter quebrado (lint e tipos do lado tocado, catracas, testes ligados e os que leem o repositório) e passa ao completo quando o PR toca arquivo sensível ou é grande. **O CI roda tudo e é o juiz do merge; a release roda tudo no PC** (D-1269). O completo, à mão:

```bash
# backend (pelo backend/.venv)
ruff check . && ruff format --check . && lint-imports && pytest
# frontend
npm run lint && npx tsc --noEmit && npx vitest run && npm run build
```

Antes de cada commit: `pytest -m "not integration" -n 6`. Catracas de tamanho de arquivo (500), de função e de tipos: **o teto nunca sobe** — divida o código.

## Armadilhas

- **Rode pelo `backend/.venv`**, nunca pelo Python global; sincronize com `bin\bootstrap.ps1 -Dev` antes de medir linha de base de catraca.
- **Código de saída de pipe mente** (`cmd | tail; echo $?` é o do `tail`): grave em arquivo e leia — em `.guia/tmp/<D-NNN>/` (fora do git), nunca fora do worktree: o log fica órfão quando ele some (já sobraram 5 em `C:\DEV`).
- **Barra invertida** de caminho do Windows numa string Python vira escape (`\b` é backspace): escreva com a ferramenta de edição ou string crua `r"..."`. O teste de encoding acusa.
- `.ps1` com acento precisa de BOM (o PowerShell 5.1 lê sem BOM como ANSI).
- `npm run format` reescreve tudo; o npm global antigo quebra `npm audit fix` — use o npm do Node 24.
- Processo se encerra **pelo PID**, nunca pelo nome; todo subprocesso tem `timeout`.
- Worktree de frontend precisa de `frontend/.env.local` com `VITE_API_URL`, senão fala com o backend de outra instância.

## Princípios

- App pequeno, de um mantenedor: **sem abstração para o futuro**.
- **Toda mudança vem com teste** — backend, tela, refatoração ou migração: cada item do pedido vira um comportamento com teste que o cobre, e o PR lista *pedido → teste* (item sem teste é "faltando", não "feito"). É o que pega a função ou a organização que somem no caminho. **Correção de defeito começa pelo teste que falha antes e passa depois.**
- Comentário explica o porquê. Sem código morto, TODO genérico ou `print` esquecido. Sem refactor de carona.
- Mudança de tela se testa no navegador.
- **Na dúvida, pergunte antes de editar.**
