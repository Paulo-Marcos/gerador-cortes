# Processo de trabalho

Fluxo de entrega, travas de funcionalidade, padrão de commit e trabalho
concorrente. Movido do `AGENTS.md` na D-786, que agora traz só o essencial e
aponta para cá.

## Fluxo de entrega: worktree → PR → main (D-822)

**Nada entra na `main` sem PR.** A `main` é o que a PROD puxa, e o PR é a única
porta: nela o CI prova a mudança **antes** de ela chegar, e não depois.

```
worktree d-NNN-slug ──PR──▶ CI + pr-audit ──squash──▶ main ──(PROD puxa quando o Paulo quiser)
                                                        └── tag vX.Y.Z quando o lote usado na PROD estiver bom
```

1. **Worktree e branch por demanda**, a partir da `origin/main`:
   `git worktree add ..\gerador-cortes-dNNN -b d-NNN-slug origin/main`.
   Branch sozinha não basta: duas frentes na mesma pasta varrem os arquivos
   uma da outra. A pasta `D:\DEV\gerador-cortes` fica na `main`, para puxar,
   ler e rodar o Guia (o estado do Guia mora nela). Sessão na nuvem já trabalha
   numa branch própria: vale como worktree (regras dela no fim desta seção).
2. **Na branch:** commits no padrão abaixo, portão local (`python bin/portao.py`,
   que roda só o que o PR pode ter quebrado; o completo é do CI e da release,
   [qualidade](qualidade.md#portão-enxuto-d-1264-d-1269)), entrada no
   `CHANGELOG` em `[Unreleased]`. Quebra de compatibilidade abre a entrada com
   `**BREAKING**` (valem também `BREAKING:`, `**BREAKING:**` e
   `BREAKING CHANGE:`): o `bin/release.py` sugere o major quando uma linha
   começa com a palavra BREAKING, em maiúsculas e inteira (a palavra no meio do
   texto não conta, D-1067, D-1068).
3. **PR contra a `main`:** `git push -u origin d-NNN-slug` e `gh pr create`, com
   o título igual ao assunto do commit. Uma demanda, um PR.
4. **CI no PR.** A proteção da `main` exige `CI ok` (o job que espera todos os
   outros, D-820), `Verificar travas de edicao` e `Auditoria registrada`
   (passo 5), com a branch **atualizada** com a `main`.
5. **Aprovação sempre pela skill:** `pr-audit` (PR do Dependabot: `pr-bump`).
   Com o veredito aprovado, o relatório vai para o PR num comentário que
   termina com o marcador do SHA auditado (D-838):

   ```
   gh pr view <N> --json headRefOid -q .headRefOid   # o SHA que foi auditado
   gh pr comment <N> --body-file <relatório>         # última linha: <!-- auditoria-aprovada sha=<SHA> -->
   ```

   O workflow `auditoria.yml` confere o marcador e grava o status
   `Auditoria registrada` naquele SHA. Só conta comentário do dono do
   repositório, e o status é do commit: push novo (commit ou rebase) nasce
   sem ele e pede auditoria do head novo.
   O merge só com o ok do Paulo, por squash (no lote, por rebase), levando a mensagem
   do commit (o Lock Check confere as marcas `[unlock:]` também no push da
   `main`):
   `gh pr merge <N> --squash --delete-branch --subject "<assunto>" --body-file <msg>`.
6. **Depois do merge:** `git worktree remove ..\gerador-cortes-dNNN` e
   `git pull --ff-only` na pasta principal.

**Lote: os prontos entram juntos, sem um esperar o outro.** A `main` exige a
branch em dia, então cada merge desatualiza os outros PRs prontos, e cada um
volta ao rebase, ao CI e à auditoria inteira. No lote, essa volta é uma para
todos, e quem chega depois só pede auditoria do que trouxe:

- **Só entra PR pronto:** CI verde e auditoria aprovada no head atual. PR em
  desenvolvimento nunca entra, nem se espera por ele, e PR pronto sozinho segue
  por squash.
- **Entra na hora.** Com A e B prontos, o lote é AB; C chega e vira ABC. O lote
  seguinte nasce em cima do anterior, antes de ele chegar à `main`, com o PR já
  aberto: até lá, o PR mostra também os commits do lote da frente.
- **Um commit por PR.** O assunto é o do PR com o ` (#N)` no fim, escrito por
  quem monta: no rebase o GitHub não o acrescenta. O corpo repete cada
  `[unlock:<id>] motivo: ...` do original.
- **Nada novo se escreve no lote.** Conflito se resolve no commit do PR
  responsável e se explica no corpo do PR do lote.
- **A auditoria olha só o que chegou:** se o commit é igual ao head aprovado, o
  que mudou depois da aprovação e como ele combina com o que já estava lá.
- **O lote da frente entrou, este fecha com o que tiver:** rebase na `main` com
  a árvore idêntica (`git diff` vazio), CI no SHA novo e uma auditoria curta de
  equivalência. O que chegar depois abre outro lote.
- **O merge é *rebase and merge***, com o ok do Paulo, para cada PR continuar um
  commit que se desfaz sozinho. Os PRs originais se fecham à mão.
- **O PR da release nunca entra em lote.** O CI roda só na ponta, e o `-Taguear`
  exige o CI verde no commit da release. Pelo mesmo motivo, um commit do meio
  nunca foi testado sozinho: um `git bisect` pode parar num estado quebrado.

**Sessão na nuvem: piloto sem o Guia (D-1268).** O estado do Guia (`.guia/`)
é ignorado pelo git, então a nuvem não vê o contador das demandas: no #548 ela
inventou a D-1297, que já era do #547. Ela também não carrega o
`~/.claude/skills` do PC. Nas próximas 5 demandas que nascerem na nuvem, o
GitHub faz o papel do Guia:

1. **O número é do GitHub.** A demanda é o PR, `#N`. Ideia que fica para depois
   vira issue, que usa o mesmo contador, e o PR que a resolve diz `Closes #N`.
   Nunca escreva `D-<N>`: os `D-NNN` já passam de 1.300, e o `D-560` existe.
   O nome da branch é o que a nuvem criar (sai `claude/<nome>`, mesmo quando o
   prompt pede outro): depois do squash ele não conta. O commit leva a área no
   escopo (`🐛 fix(fila): ...`), e o squash acrescenta o ` (#N)` ao assunto. Depois de abrir o PR, a sessão
   acrescenta o fragmento `changelog.d/PR-<N>.<categoria>.md`, com o texto
   começando por `- ` na margem (sem ele a release recusa o fragmento) e
   terminando em `(#N)`. Na nuvem, o `gh pr` não funciona (o proxy recusa
   GraphQL); a sessão abre o PR pela ferramenta dela ou pelo `gh api`.
2. **As skills por etapa** são as da tabela do `AGENTS.md`. As globais chegam
   pela conta do claude.ai; nunca as copie para este repositório, que é público.
3. **Quem escreveu não audita, mas chama quem audita** (D-1311). Com o PR
   aberto, a própria sessão chama uma subagente em Opus, de contexto limpo, com
   o pedido fixo *"Audite o PR #N, head `<sha>`, com a pr-audit. Abra o
   relatório com o modelo e 'contexto limpo'; se aprovar, termine com
   `<!-- auditoria-aprovada sha=<sha> -->`; se reprovar, sem o marcador"*, sem
   resumo nem opinião da autora. **Uma tentativa por head:** o relatório vai
   para o PR como veio, aprovado ou reprovado, e só o aprovado termina com o
   marcador `<!-- auditoria-aprovada sha=<head> -->`. Reprovou, a sessão corrige
   e chama a subagente de novo para o delta: o que mudou desde o head auditado
   e o que essa mudança toca. Da segunda rodada em diante, o pedido fixo
   acrescenta *"A rodada anterior auditou o head `<sha-anterior>`, com o
   relatório no PR: audite o delta"* (D-1315); sem esse SHA, a `pr-audit` não
   sabe de onde partir e refaz a auditoria inteira. Head novo sem mudança de conteúdo (rebase ou
   branch atualizada com a `main`) também pede rodada, curta: a subagente
   confere o range-diff e reaprova. Os comentários da nuvem saem com a conta do
   dono, por isso o `auditoria.yml` os aceita. Isso afrouxa a D-838, que
   proibia a nuvem de comentar o marcador: a separação é garantida pela regra,
   e não por trava técnica. Por isso o relatório abre dizendo o modelo e que o
   contexto era limpo, e o ok do Paulo no merge confere. Quando a `main` anda
   depois da auditoria, alguém precisa pedir à sessão "atualize e reaudite":
   conte quantas vezes isso acontece nas 5 demandas, que é o custo de não ter
   a fila.
4. **O merge segue com o ok do Paulo**, por squash (ou no lote, por rebase). A prova de tela no
   navegador e o unlock de teste travado continuam no PC, onde estão os dados
   dos canais e o Windows.

Demanda que nasce no PC continua no Guia. Cada demanda nasce num lugar só: a
da nuvem não ganha `D-NNN` nem passa pelo `guia queue import`. No fim das 5, a
pergunta decide: *senti falta da fila?* Se não, o Guia se aposenta. Se sim,
fica só a fila de integração, lendo os PRs.

**PR não é release.** A `main` acumula no `[Unreleased]`; a PROD puxa a `main`
quando o Paulo quer usar o que entrou. A release é a decisão de dizer "este lote
está bom". O `bin\release.ps1` faz em dois atos, com o PR no meio (D-823):

1. Num worktree na branch `release-vX.Y.Z`, criada da `origin/main`:
   `.\bin\release.ps1 X.Y.Z -Resumo "..."` roda o portão **completo** (backend com
   os `integration`, frontend e renderer; nunca o enxuto), sobe a versão, fecha o
   `[Unreleased]` e commita. O PR segue o fluxo acima.
2. Depois do merge: `.\bin\release.ps1 X.Y.Z -Taguear` acha o commit da release
   na `origin/main` pelo assunto, com ou sem o ` (#N)` que o squash acrescenta
   (D-891), e cria a tag anotada **só com o CI verde naquele SHA**. O resumo da
   tag é o primeiro parágrafo do corpo: faça o merge com o `--body-file` da
   mensagem do commit, como nos outros PRs. Se o corpo não começar pelo resumo,
   a tag é recusada; `-Taguear -Resumo "..."` o informa à mão.
   O push da tag dispara o `release.yml`, que cria o rascunho da release.

A última tag é o ponto estável de volta: o `bin/backup-prod.py` da PROD
antes de todo pull nela, por causa das migrations do boot (ele salva a instalação
em que está).

### Conflitos: resolvem-se na branch, antes da aprovação

A `main` nunca recebe resolução de conflito. Quando um PR entra, os outros
abertos ficam **desatualizados** (a proteção exige a branch em dia), e cada um
se atualiza no próprio worktree:

```
git fetch origin
git rebase origin/main          # resolva arquivo a arquivo
git diff origin/main -- <arquivo> | grep "^-"   # "manter os dois" já comeu função
<portão local>
git push --force-with-lease     # só na própria branch, nunca na main
```

O CI roda de novo e a `pr-audit` revê o head novo (e comenta o marcador com o
SHA novo). A exigência de branch em dia
existe por causa do **conflito semântico**, que o git não vê: um PR renomeia uma
função, o outro acrescenta uma chamada ao nome antigo; cada um passa sozinho, a
soma quebra. Só o CI rodando sobre a combinação pega.

Duas demandas no mesmo arquivo: prefira em sequência (`depends`); se forem em
paralelo, a menor entra primeiro e a maior se atualiza sobre ela.

## Protocolo de alteração (travas de funcionalidade)

> Vale para qualquer agente.

### Antes de editar QUALQUER arquivo

1. Veja se ele aparece em [`.guia/locks/registry.yaml`](.guia/locks/registry.yaml) (`python bin/check-lock.py check <arquivo>`).
2. Se aparecer, **o arquivo está travado**: pode ler, mas não pode editar, apagar, renomear, mover nem recriar em outro caminho.
3. Antes de pedir desbloqueio, explique: o `id` da trava, o que ela protege, por que a mudança toca nela, o impacto esperado, o risco de regressão e a alternativa sem mexer no arquivo.
4. **Peça autorização explícita ao desenvolvedor.** Não decida sozinho e não contorne (renomear, refazer noutro lugar, dividir em vários).
5. Criar arquivo novo, inclusive teste, é livre, com as exceções abaixo. Desde a D-925 a trava `testes-sao-contrato` cobre só modificar, apagar ou renomear teste existente (desde a D-1241, também os `*.test.cjs`, `*.test.mjs` e `scripts/test-*.mjs`; desde a D-1253, qualquer `*.test.*` ou `*.spec.*`; e os `.py` da suíte de ponta a ponta, `backend/e2e/`, com o canal inventado e as sondas). As outras três cobrem o que decide se esses testes valem:
   - `coleta-dos-testes` (D-1241, D-1228): `conftest.py`, `*pytest.ini`, `*pytest.toml`, o `frontend/vitest.config.ts` e a preparação que ele carrega, `frontend/vitest.setup.ts`. **Criar também pede a marca**: um `conftest.py` novo pula a coleta, e um `pytest.toml` novo passa na frente do `pytest.ini`. O `backend/pyproject.toml` fica livre porque, com o `pytest.ini` presente, o pytest ignora o que ele diz de teste;
   - `fluxos-do-github` (D-1242): tudo em `.github/workflows/`, workflow novo incluído. O PR do Dependabot que sobe uma action reprova no Lock Check, porque o robô não escreve a marca. Isso não trava o lote: a `pr-bump` fecha esses PRs num commit local, que leva a marca;
   - `regras-das-travas` (D-1227): o próprio Lock Check (abaixo).

As travas protegem **funcionalidades homologadas**, não contextos de arquitetura: um arquivo pode estar em várias, um contexto inteiro pode não ter nenhuma.

### Como o desbloqueio funciona

O commit leva **uma marca por trava que casa** com os arquivos alterados:

```
[unlock:<feature-id>] motivo: <razão curta>
```

O hook `.githooks/commit-msg` e o workflow `.github/workflows/lock-check.yml` validam. Instale o hook uma vez por clone e confirme que ficou ativo — uma IDE pode revertê-lo em silêncio (D-261):

```powershell
git config core.hooksPath .githooks
git config --get core.hooksPath   # deve responder .githooks
```

### O juiz vem do base (D-1227)

No PR, o CI não roda o verificador nem as regras que o próprio PR traz. O `lock-check.yml` tira do **base** (a ponta da `main`) o `bin/check-lock.py`, o `.guia/locks/registry.yaml` e o `.guia/locks/lock-ignore.txt`, copia para fora do checkout e roda essa cópia contra o diff do PR. No push da `main`, o base é a ponta anterior. Na dúvida o check reprova: sem o SHA do base (D-1240), ou com uma linha do diff que ele não sabe ler, não há aprovação nem com marca; o hook local também bloqueia o commit quando o git falha (D-1229). Daí saem três consequências:

- mexer num dos três pede `[unlock:regras-das-travas] motivo: ...`;
- regra mudada **só vale depois do merge**: afrouxar a trava e mudar o teste no mesmo PR ainda pede a marca do teste. O hook local, ao contrário, lê as regras da sua árvore, e as duas respostas podem divergir nesse PR;
- o PR que aperta uma regra não é julgado por ela no CI.

**O que isto não fecha.** `.github/` não tem trava técnica contra quem reescreve o juiz: o `lock-check.yml` que roda no PR é o do próprio PR. A trava `fluxos-do-github` é julgada pelo workflow que roda, então ela cobra a marca de um workflow novo (um job de mesmo nome incluído) e da edição dos outros, mas quem edita o `lock-check.yml` pode tirar o passo que a aplica. Esse resto depende da auditoria do PR (`pr-audit`), do ok do Paulo para tudo em `.github/` e da proteção da `main`. A marca também não prova autorização: quem escreve o commit escreve a marca. E as travas julgam o arquivo, não o que acontece quando o CI roda: código que ele executa no mesmo job, dentro do processo de teste ou antes dele, venha do produto, de um teste novo ou de uma dependência, ainda pode sabotar a rodada. Isso fica com a auditoria (`pr-audit`, e `pr-bump` nas dependências). O que é declarado tem teste (D-1253): um gancho da coleta do pytest declarado fora do `conftest.py` reprova (o que se monta em tempo de execução fica no limite acima), e o `test:cards` do video-renderer, que roda os testes em JavaScript puro, tem o valor cobrado.

Se um verificador quebrado chegar à `main`, todo PR passa a ser julgado por ele, o conserto inclusive. Os testes do `check-lock.py` no `CI ok` rodam a cópia do PR e existem para barrar isso antes do merge.

---

## Padrão de commit (Conventional Commits + gitmoji)

Mensagem em português, no imperativo, com o emoji **antes** do tipo (D-091):

```
<emoji> <tipo>(<D-NNN>): <descrição imperativa, minúscula, sem ponto final>

[corpo: o PORQUÊ, não o "o quê"]

[unlock:<feature-id>] motivo: <razão>   ← só quando tocar arquivo travado
Co-Authored-By: <nome> <email>           ← em commit assistido por IA
```

| Tipo | Emoji | Quando |
|---|---|---|
| `feat` | ✨ | capacidade nova |
| `fix` | 🐛 | correção de defeito ou regressão |
| `refactor` | ♻️ | reestrutura sem mudar comportamento |
| `chore` | 🧹 | manutenção, dependências, configuração |
| `docs` | 📝 | documentação |
| `style` | 🎨 | formatação, sem lógica |
| `test` | ✅ | testes |
| `perf` | ⚡ | desempenho |
| `ci` | 👷 | pipeline de CI |
| `merge` | 🔀 | merge de branch ou worktree |

Escopo `(D-NNN)` sempre que houver tarefa (`(E-NNN)` para épico). Na sessão
da nuvem, o escopo é a área, nunca um `D-NNN` (piloto D-1268, acima). **Um commit por funcionalidade**: stage misturado se divide antes de commitar.

---

## Execução concorrente (worktree e árvore compartilhada)

- **Um worktree por demanda** (ver o fluxo de entrega acima). Frentes na mesma árvore contaminam os commits umas das outras. As regras abaixo valem para a árvore principal, que outras sessões também usam.
- **Commit com pathspec**: `git commit <arquivos> -F msg`. Nunca `git add -A` nem `git commit` sem caminho numa árvore compartilhada. Confira `git diff --cached --name-only` antes. **Exceção que o pathspec não protege:** se o mesmo arquivo tem hunks de outra sessão, o pathspec os leva junto.
- **Nunca `git stash`** para medir linha de base numa árvore compartilhada — o `stash@{0}` muda de dono. Use `git worktree add` ou `git diff HEAD -- <arquivo>`.
- Depois de resolver conflito de rebase, rode `git diff main -- <arquivo> | grep "^-"` antes do `--continue`: "manter os dois lados" já comeu corpo de função.
- **Worktree de frontend precisa de `frontend/.env.local` com `VITE_API_URL`** antes de subir o Vite. Sem ele, a URL da API cai no padrão e o frontend fala com o backend de **outra** instância.
- **Guia Fluxo:** passe sempre o id explícito (`finish D-NNN`, `ready D-NNN`) — o `current-task.json` é compartilhado e deriva entre sessões. O `finish` padrão gera mensagem no formato antigo; com arquivo travado, use `--no-commit` e faça o commit à mão com as marcas.
- Tarefa que **reescreve histórico** (`git filter-repo` e afins) roda sozinha, com o backend e as outras sessões parados.
