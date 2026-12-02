---
trigger: model_decision
description: Utilizar quando for mexer no backend (Python/FastAPI).
---

# Backend (Python / FastAPI)

O essencial deste escopo — vale com ou sem skill instalada:

- Camadas: `routers/` (só HTTP) → `services/` (orquestração) → `domain/` (regras puras: sem FastAPI, SQLAlchemy, HTTP nem `models`) / `infrastructure/` (mundo externo). O import-linter (`backend/pyproject.toml`) reprova import na direção errada.
- **Toda mudança vem com teste** que cobre cada item do pedido (código novo em `domain/` ou `services/` tem, no mínimo, o caminho feliz). Regra de negócio catalogada: cite a RN na docstring (`docs/dominio/regras-de-negocio.md`).
- Correção de defeito começa pelo teste que reproduz o bug: ele falha antes da correção e passa depois (antes/depois no `ready --validation`). Sem refactor de carona nem teste enfraquecido.
- DDD **pragmático**: vocabulário do glossário, ciclos de vida no domínio. Sem aggregates, CQRS ou repositórios de brinde.
- Todo subprocesso tem `timeout`; processo se encerra pelo PID, nunca pelo nome.
- Transação (ADR-0016): o caso de uso é a unidade de trabalho — o service abre a sessão com `async with AsyncSessionLocal() as db, db.begin():`; service chamado por outro recebe o `db`; nenhuma escrita pendente atravessa I/O longo (IA, ffmpeg, rede); router não abre sessão nem faz commit.
- Portão antes de declarar pronto: `python bin/portao.py` (só o que o PR pode ter quebrado; o CI roda tudo). O completo: `ruff check .`, `ruff format --check .`, `lint-imports`, `pytest`.
- Rode tudo pelo `backend/.venv`, nunca pelo Python global. Antes de medir a linha de base de uma catraca (listas `EXCECOES`), sincronize com `bin/bootstrap.ps1 -Dev`: medida em ambiente defasado reprova no CI (D-795).

Skills, quando disponíveis:

- `clean-architecture-guardian` para camadas e dependências (a lente macro);
- `clean-code-review` para legibilidade de função e nome (a lente micro);
- `domain-driven-design` só no modo estratégico (contextos e linguagem).

Não se aplicam aqui (são de projetos .NET): `ddd-implementation`, `csharp-craft`, `ef-core-data-architect`, `tdd-dotnet`.

Regras completas: `AGENTS.md`.
