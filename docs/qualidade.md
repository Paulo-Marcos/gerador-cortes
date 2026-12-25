# Qualidade: os portões e o que fazer quando um reprova

O que o projeto confere sozinho, a cada commit e no CI — e o que fazer quando uma
dessas conferências reprova. A regra por trás de todas: **o que pode ser medido
por máquina não fica a cargo da palavra do agente** (o portão consultivo do
`guia finish` teve 557 "ok" com 61 arquivos acima do limite; D-771).

## Portão de qualidade

Três lugares rodam o portão, e cada um roda um tanto (D-1269):

| Quando | Quem roda | O quê |
|---|---|---|
| Ship do PR | `python bin/portao.py`, no PC | só o que o PR pode ter quebrado: lint e tipos do lado tocado, catracas, testes ligados aos arquivos tocados e os que leem o repositório. Arquivo sensível ou PR grande: os oito passos abaixo |
| PR e `main` | CI do GitHub, **o juiz do merge** | tudo: o backend inteiro em Linux (3.11 e 3.13) e Windows, o frontend, o renderer, o npm audit e a suíte de ponta a ponta no Chromium (`backend/e2e/`) |
| Release | `bin/release.py` (`rodar_portao`), no PC | tudo: o backend com os `integration`, o frontend e o renderer. `test_release_portao_completo_d1269.py` prende a lista |

"Pronto" é o portão do ship verde **e** o CI verde no head. O portão completo à mão, pelo
`backend/.venv` (sincronizado com `bin\bootstrap.ps1 -Dev`):

```bash
# backend
ruff check . && ruff format --check . && lint-imports && pytest
# frontend
npm run lint && npx tsc --noEmit && npx vitest run && npm run build
```

- **O portão num comando só: `python bin/portao.py`** (da raiz de qualquer worktree, que ele confere). É o comando do `delivery.gate.full` do `.guia/process.json`, que o `guia ship` roda sobre a árvore já commitada (D-1078). Decide sozinho entre o enxuto e o completo (os oito passos acima, com o pytest em `-m "not integration" -n 6`), para no primeiro que falhar e sai com o código dele. A primeira linha diz qual rodou e por quê (`== Portão DELTA desde <sha> ...` ou `== Portão COMPLETO: <motivo>`), repetida antes da linha de reprovação. Detalhe em [Portão enxuto](#portão-enxuto-d-1264-d-1269).
- **O que se perde:** o CI roda o frontend só no Linux. Uma falha do frontend que só acontece no Windows (caminho, fim de linha, relógio) aparece no PC só se estiver num dos testes envolvidos; fora deles, passa pelo ship e pelo CI e só reprova na release. O backend não tem esse ponto cego: o CI o roda inteiro no Windows. Os testes `integration` (pyright, encoding, caminhos citados, coleta e boa parte do Lock Check) ficam fora do portão do ship nos dois modos, como desde a D-1078: só o CI e a release os rodam. São 142 testes na raiz de `backend/tests`, 6 min medidos com a máquina ocupada; no PR desta regra, a varredura da D-1253 reprovou no CI um nome que o portão completo tinha deixado passar.
- **Não rode `npm run format`** (prettier `--write`): o CI não usa prettier e o comando reescreve o repositório inteiro.
- **Nunca declare verde pelo código de saída de um pipe** (`cmd | tail; echo $?` mostra o código do `tail`). Grave a saída num arquivo e leia, em `.guia/tmp/<D-NNN>/` (fora do git), nunca fora do worktree: o log fica órfão quando ele some (já sobraram 5 em `C:\DEV`).
- No Windows, `lint-imports > NUL` sai com 1 mesmo com todos os contratos KEPT (a impressão do `rich` em cp1252). Rode com `PYTHONUTF8=1` ou grave a saída em arquivo (em `.guia/tmp/<D-NNN>/`).
- **Confira o encoding depois de uma edição feita por agente**: tsc, eslint e vitest não pegam mojibake. O teste `tests/test_sem_mojibake_d668.py` pega — e, por ser pesado, fica fora do ciclo rápido: rode-o explicitamente (`pytest tests/test_sem_mojibake_d668.py`).

### Portão enxuto (D-1264, D-1269)

O portão completo leva de 7 a 21 min, um por vez nesta máquina; o CI roda mais do que ele em ~8 min (mediana de 100 pushes na `main`). A D-1262 gastou 42 min de ships num commit que o CI já tinha provado em 7. O enxuto de um PR que toca os dois lados levou 3,6 min (159 de 576 arquivos de teste do backend e 123 de 644 do frontend). Regra e contrato em `bin/portao_delta.py`; quem roda sempre, em `bin/portao_leitores.py`; testes em `backend/tests/test_portao_*_d1264.py` e `*_d1269.py`.

**A base** é algo que já passou por um portão completo, e o delta se mede dela até o HEAD:

1. `GUIA_GATE_MODE=full` → completo. Valor que não seja `delta` nem `full` → completo.
2. `GUIA_GATE_BASE=<sha>` (o Guia informa) → a base, se for um commit deste PR (`origin/main..HEAD`) que não passou só no delta, ou o ponto da `main` de onde o PR saiu; se não for, completo.
3. Sem a variável: o commit mais recente de `origin/main..HEAD` que está no `.guia/gate-passed.json` da árvore principal, com a mesma impressão dos comandos do `delivery.gate.full` e que não passou só no delta.
4. Sem nenhum (o primeiro ship): **o ponto da `main` de onde o PR saiu**, `git merge-base HEAD origin/main`. O delta é o PR inteiro.
5. Sem base (o HEAD não está à frente da `main`, ou não há `origin/main`), com a árvore suja (o diff não vê o que não foi commitado) ou com uma chamada do git falhando (o diff, o tree do HEAD, a pasta do Guia) → completo.

- **Deltas não se encadeiam.** Passagem enxuta não vira base, e o teto vale para o acumulado: o portão anota o modo de cada passagem em `.guia/gate-modos.jsonl` (só acrescenta linha, para dois worktrees não apagarem a anotação um do outro; vale a última de cada tree), e uma entrada com `"mode": "delta"` também não serve. Se a anotação de um delta verde falhar, o portão reprova. Base achada pelo portão com o mesmo tree do HEAD não anota: o tree já passou no completo (a informada por `GUIA_GATE_BASE` anota sempre, porque não traz essa prova); compara-se o tree (`<sha>^{tree}`), não o commit (D-1267).
- **O CI do commit da `main` não é lido.** A proteção da `main` exige `CI ok` e a branch em dia, vale para administradores, e o PR sai da ponta da `main`: por squash ou em lote por rebase, o tree da ponta depois de cada merge já passou pela suíte inteira. (Os commits do meio de um lote não passaram sozinhos, mas nenhum PR em dia parte deles.) Ler o estado traria a rede para o portão e faria o PR saído de uma `main` recém-mergeada rodar completo durante os ~8 min do CI dela. Se a `main` estiver vermelha por fora (um alerta novo de npm), o CI do próprio PR acusa.
- **Com o Guia 0.12**, que não manda variável, o enxuto vale já no primeiro ship. **O 0.13** manda `GUIA_GATE_MODE=full` no primeiro ship, e aí ele roda completo.

**Pequeno** é, desde a base: até **25 arquivos** e **1000 linhas** (somadas + tiradas), só criados ou alterados, e nenhum destes:

- dependência: `package.json`, lockfile (`package-lock.json`, `*.lock`, `pnpm-lock.yaml`), `requirements*`, `pyproject.toml`;
- coleta e config de teste, lint ou build: `conftest.py`, `pytest.ini`, `setup.cfg`, `tox.ini`, `vitest.config.*`, `vite.config.*`, `tsconfig*`, `.eslintrc*`, `eslint.config.*`, `.importlinter`, `tailwind.config.*`, `postcss.config.*`;
- CSS de `frontend/src/` (D-1266): só o `npm run build` a passa pelo Tailwind e pelo PostCSS, e o delta não o roda;
- `.github/`, `bin/` (o próprio portão), `backend/app/migrations/`, `backend/openapi.json`, `.guia/locks/`;
- arquivo apagado ou renomeado (quem o importava não aparece no diff) ou binário;
- qualquer arquivo fora do que o delta sabe seguir: `.py` de `backend/app` e `backend/tests`, `frontend/src/`, `video-renderer/src/`, `docs/`, `changelog.d/` e os `.md` da raiz. O resto (ex.: `video-renderer/protocol/`, o worker Node, `theme.config.json`, scripts) roda completo.

O teto era 12 e 400 (D-1264), pensado para o re-ship. Ele não protege a escolha dos testes: a do conjunto é a soma da de cada arquivo, e por arquivo ela bate com o que executa (medido com cobertura por teste: dos 3.247 pares "arquivo do app, teste que o executa", 3 ficaram de fora, todos dos `test_timeline_math*`, que não importam a configuração que executaram: pelo que parece, resto de outro teste no mesmo processo). Nos 150 últimos commits da `main`, 98 não tocam nada da lista acima: 12/400 cobre 57 deles, 25/1000 cobre 78, 30/1500 só mais 5. Fica um teto porque o PR grande é o que mais perde com uma volta de CI vermelho, e o completo pesa menos nele.

**O que o delta roda**, na ordem do completo:

| Passo | Quando |
|---|---|
| `ruff check`, `ruff format --check`, `lint-imports` | o delta toca `backend/` |
| `pytest -m "not integration" -n 6` com a **camada de varredura** (todos os `test_*.py` da raiz de `backend/tests`: catracas de tamanho, docs, CI, travas), os **leitores** das subpastas, os testes tocados, os que importam um arquivo tocado, por tabela (grafo de imports de `backend/app` e `backend/tests`), e os que **citam o nome** de um arquivo tocado | sempre |
| `npm run lint`, `npx tsc --noEmit` | o delta toca `frontend/src/` ou `video-renderer/src/` (que o vitest do frontend importa pelo alias `@video-renderer`) |
| `npx vitest related --run <leitores> <testes que citam um tocado>`, e, se o delta toca o frontend ou o renderer, também os tocados e as catracas de design | sempre |

- **Leitor** é o teste que lê o repositório como dado: varre pastas, chama o `git ls-files` ou abre um arquivo pelo caminho. Ele não importa ninguém, e nem o grafo nem o `vitest related` o acham (a `opacidadeArbitraria` barrou a D-1244 no completo). Roda sempre, dos dois lados (menos o que tem a marca `integration`). Não há lista: a marca é o meio de ler. No frontend, um módulo do Node (`node:fs`, `child_process`...), `import.meta.glob` ou `?raw`; no backend, `__file__`, a raiz do repositório, a pasta corrente ou `getsource`. São 102 arquivos no frontend e 109 no backend (65 deles já na camada de varredura). Um gancho de auditoria do Python na suíte inteira não achou outro teste que abra arquivo seguido pelo delta.
- Não roda lint nem tipos do lado que não foi tocado: eles não mudam de resultado desde a base.
- Não roda o `npm run build`, que **pode** mudar de resultado com o delta: é o único passo que processa a CSS (um `@apply` inválido no `index.css` passa no lint, nos tipos e no vitest). Por isso CSS de `frontend/src/` e a config do Tailwind e do PostCSS rodam completo (D-1266). O que só o build ainda pegaria, o CI pega.
- Um `conftest.py` que importa **diretamente** um arquivo tocado leva a pasta inteira; por tabela, não (o da raiz importa a `fabrica_de_shorts`, e dela se chega a quase tudo: tocar `ciclo_corte.py` selecionava 553 de 559 arquivos; com a regra, 225).
- Acima de 400 arquivos de teste selecionados, o pytest roda o backend inteiro (a linha de comando passaria do limite do Windows). O `npx` é um `.cmd`, e o cmd.exe corta em 8191 caracteres: o vitest se divide em lotes de 7000.
- Um teste que cita o arquivo do outro lado (`ganchoDoShort.test.ts` lê `gancho_short.py`; `test_instrucao_json_d1018.py` lê `manualPrompt.ts`) já é leitor; a citação do nome, com extensão, ainda pega o apoio que os testes importam.
- O que escapar, o CI pega: um teste que só reprova junto com outro não escolhido, o que só o build vê, o `integration`. Para forçar o completo: `GUIA_GATE_MODE=full`. Com o Guia 0.12, o ship pula o portão num tree que já passou (inclusive no delta): use `guia ship --rerun-gate`.

### Níveis de teste do backend (D-751)

O **suíte completo** (`pytest` sem filtro) roda no CI, em todo PR, e na release; "pronto" é o portão do ship mais o CI verde, e ninguém precisa rodá-lo à mão (D-1269). No dia a dia há níveis mais rápidos. Tempos medidos em 23-24/09/2026 nesta máquina (variam com a carga):

| Momento | Comando (em `backend/`) | Custo medido |
|---|---|---|
| Enquanto edita | `pytest --testmon` | 2 s sem mudança; 13 s mudando `hms_to_seg` (132 testes) |
| Antes de cada commit | `pytest -m "not integration" -n 6` | ~50 s (3.474 testes; ~2 min em série) |
| Ao fechar uma demanda | `python bin/portao.py` (o ship o roda) | o enxuto, ou 7 a 21 min no completo |
| Na release, no PC | `pytest -m "not integration" -n 6` e depois `pytest -m integration -n 4`: as duas partes somam a suíte | 12,5 min no PC (12 núcleos, 24/12/2026): 4,6 min os leves (~7.900 testes) e 7,9 min os `integration` (300); num processo só, 40 min na 0.8.0 |
| No CI | `pytest -n auto` | ~8 min o CI inteiro (mediana de 100 pushes na `main`) |

- **`integration` marca o teste pesado pelo recurso que ele usa**, não pelo nome: processo externo real (ffmpeg, worker Node, OpenCV), codificação de imagem, ou uma varredura que custa segundos. Teste novo com esse perfil nasce marcado. **Varredura rápida não se marca** (D-805): as catracas de tamanho custam menos de 1 s e, marcadas, ficavam fora do ciclo antes do commit.
- **O testmon só enxerga código Python executado.** Mudou `pyproject.toml` (contratos), `openapi.json`, script Node ou JSON de fixture: rode o suíte completo.
- A primeira `pytest --testmon` constrói a base local (`.testmondata`, fora do git) rodando tudo, em cerca de 7 min. `--testmon` não funciona com `-p no:cacheprovider`: o plugin lê opções do cache do pytest.
- **Em paralelo (pytest-xdist), use `-n 6` no ciclo antes do commit.** Com 6 processos, 4 rodadas seguidas passaram inteiras; com 4 ou 12 apareceram falhas. Dois testes conhecidos podem falhar por ambiente, não por defeito — se um deles falhar, rode de novo em série: `test_os_dois_robos_nunca_dividem_a_porta` (consulta portas e processos da máquina; D-737) e `test_o_app_continua_respondendo_enquanto_o_disco_apaga` (sensível à disputa de CPU; D-752). Falha em qualquer outro teste é real. A release usa o mesmo `-n 6` nos leves e roda os `integration` à parte, com 4 processos. Na única rodada medida no PC, os `integration` passaram inteiros (298 passaram, 2 pulados) e um teste leve falhou porque o processo dele não subiu em 1 s; o prazo passou para 5 s. As partes rodam uma depois da outra, cada uma com limite de 60 min, e a primeira que reprova para a release.

## As catracas

Uma catraca guarda a situação de um dia (a "linha de base") e só deixa andar para
um lado. Quem piora é barrado; quem melhora é obrigado a **baixar o teto** no mesmo
commit, e a melhoria fica travada.

| Catraca | Teste | Limite | Ciclo rápido? |
|---|---|---|---|
| Tamanho de arquivo | `backend/tests/test_tamanho_de_arquivo_d771.py` | 500 linhas (backend, frontend, renderer) | sim |
| Tamanho de função (Python) | `backend/tests/test_tamanho_de_funcao_d772.py` | complexidade 10, 40 instruções | sim |
| Tamanho de função (frontend) | `frontend/src/shared/qualidade/__tests__/tamanhoDeFuncao.test.ts` | 100 linhas | sim (vitest) |
| Tipos (pyright) | `backend/tests/test_tipos_pyright_d773.py` | erro novo por arquivo e regra | não (~60 s) |
| Design: estilo inline | `frontend/src/shared/qualidade/__tests__/estiloInline.test.ts` | `style={{` com chave que não seja `--*` | sim (vitest) |
| Design: tokens legados | `…/__tests__/tokensLegados.test.ts` | `var(--wb-`, variáveis curtas da `.ap`, `bg-bg-*`, `text-text-*`, `surface-[123]`, `accent-[2-7]00` | sim |
| Design: caixa-alta | `…/__tests__/caixaAlta.test.ts` | `uppercase`, `textTransform` | sim |
| Design: vidro | `…/__tests__/vidroSoNaCasca.test.ts` | `backdrop-filter` e `backdrop-blur` fora de `.cc-vidro-casca` | sim |
| Design: feixe | `…/__tests__/feixeSoNoLugar.test.ts` | `bg-feixe`, `text-feixe`, `cc-fio`, `--cc-feixe` fora dos lugares marcados (nasce zerada) | sim |
| Design: território do canal | `…/__tests__/territorioDoCanal.test.ts` | `cc-canal-a/b` (nasce zerada) | sim |
| Design: transição e foco | `…/__tests__/semTransicaoTotal.test.ts` | `transition-all`, `transition: all`, `outline-none` sem foco desenhado na linha | sim |
| Design: fontes do index | `…/__tests__/fontesDoIndex.test.ts` | famílias que o `index.html` pede (2: teto final, D-1139) | sim |
| Design: cor literal em CSS | `…/__tests__/corLiteralCss.test.ts` | cor literal nos `.css` fora de `styles/tokens.css` (estende a `corLiteral`) | sim |
| Design: tamanho de fonte arbitrário | `…/__tests__/fonteArbitraria.test.ts` | `text-[Npx]` fora da escala (estende a `pisoDeFonte`) | sim |
| Design: um primário por tela | `…/__tests__/umPrimarioPorTela.test.ts` | `data-variant="primary"` no HTML de cada tela: `esperarPrimarios` no teste de render da tela | sim |

**Reprovou?**

- **Arquivo ou função novos acima do limite:** divida por responsabilidade — o que
  sai é uma coisa só, que se descreve numa frase (D-806, D-807). **Nunca acrescente
  à lista de exceções nem suba um teto:** afrouxar catraca é decisão do dono.
- **"Baixe o teto" / "remova da lista":** você melhorou algo; atualize a lista no
  mesmo commit.
- **Catraca de design (E-069):** a linha de base de cada uma é um `linhasDeBase/<nome>.json` ao lado do teste (caminho → teto), medido com `git ls-files`: arquivo novo precisa de `git add` para ser visto. Quem melhora baixa o teto no JSON; o motor é `catraca.ts` e as regras, `definicoes.ts`. Aceitar uma exceção nova (arquivo permitido do feixe, isento do vídeo) é decisão do dono.
- **Erro de tipo novo:** corrija o tipo. Se a contagem mudou **sem o código mudar**,
  foi uma dependência: meça de novo no `.venv` sincronizado (D-795).

## Outros portões

| Portão | Teste | Barra |
|---|---|---|
| Ambiente = lock | `backend/tests/test_ambiente_bate_com_lock_d796.py` | `.venv` com versão diferente do `requirements.txt` (o lock). Rode o bootstrap. |
| Encoding | `backend/tests/test_sem_mojibake_d668.py` | mojibake, caractere de controle (barra invertida de caminho do Windows interpretada numa string) e `.ps1` com acento sem BOM |
| Actions por SHA | `backend/tests/test_actions_por_sha_d780.py` | `uses:` por tag e workflow sem `permissions:` |
| Camadas | `lint-imports` (`[tool.importlinter]`) | import na direção errada |
| Contrato HTTP | `tests/test_contrato_openapi_d664.py` | rota que mudou sem atualizar `openapi.json` |
| Dependências | `pip-audit` (lock) e `bin/npm_audit_gate.py` no CI | vulnerabilidade alta ou crítica conhecida. No npm, só barra o PR que muda o `package.json`, o `package-lock.json` ou o `npm-shrinkwrap.json` da pasta; nos outros, avisa com os GHSA e deixa passar (D-1265). Alerta sem correção: exceção datada no script (D-872) |

## Dependências

- **Python:** `requirements.in` é a intenção; `requirements.txt` é o lock gerado
  (versão exata e hash de cada arquivo). Não edite o `.txt` à mão: edite o `.in` e
  regenere com o comando do cabeçalho do lock (precisa do `uv`). Ver `docs/SETUP.md`.
- **`backend/.python-version` é o Python do Dependabot** (D-1261): o piso do
  projeto (3.11), o mesmo `--python-version` dos três locks e a menor versão da
  matriz do CI. Sem ele, o Dependabot resolve no Python mais novo que tem; lá o
  matplotlib da diarização não tem wheel, o build do fonte não consegue baixar o
  freetype e o job do Dependabot fica vermelho na `main`. Subiu o piso? Mude os
  três juntos; `test_python_do_dependabot_d1261.py` cobra. O PR do Dependabot
  segue sendo só o sinal: ele recompila com `pip-compile` no Linux, que perde os
  marcadores de plataforma do lock `--universal` (o `colorama` do Windows some, o
  `uvloop` perde o `sys_platform != 'win32'`), e por isso o job Windows reprova
  nele. O lote se refaz com a skill `pr-bump`.
- **Node:** `package-lock.json` por pacote (`frontend/`, `video-renderer/`). Use o
  npm que vem com o Node 24; um npm global mais antigo na frente do PATH quebra o
  `npm audit fix` (erro `edgesOut`).
- Atualização em lote, nunca bump por bump: skill `pr-bump`.
- **`scheduler` sobe junto com o `react-dom`** (D-1256): o frontend o declara exato,
  porque o `assentar()` dos testes agenda na fila do React, e ela só é a mesma se
  houver uma cópia só. O Dependabot agrupa `react`, `react-dom` e `scheduler`
  (grupo `react-e-scheduler`); num lote à mão, ponha o `scheduler` na faixa que o
  `react-dom` novo pede. Uma cópia aninhada reprova em `schedulerUnico.d1256.test.ts`.
- **Tetos que esperam o ok do dono**, porque a versão seguinte só passa mudando arquivo
  travado: Remotion 4.0.539 (a 4.0.540
  registra um ouvinte no `window` ao ser importada, e o `buscaNoHistorico.d1239.test.tsx`
  não o tem) e a família `@radix-ui` (o `react-dismissable-layer` 1.2.2 escreve
  `pointer-events` já no HTML do servidor, e o `pecasDaCasca.d1144.test.tsx` só desconta um).
  O Remotion sobe junto no `frontend/` e no `video-renderer/`.
- **O ESLint tem uma versão por pacote:** 10 no `video-renderer/`, 8 no `frontend/`, que ainda
  usa o `.eslintrc.cjs`, formato que o 10 removeu (a migração dele segue na D-825). No renderer,
  as regras vêm embutidas no `@remotion/eslint-config-flat`, até as recomendadas do ESLint: as
  três que o 10 passou a recomendar (`no-unassigned-vars`, `no-useless-assignment` e
  `preserve-caught-error`) só chegam quando o Remotion as trouxer.
- **Os `overrides` de `semver` e `minimatch` no `video-renderer/`** existem porque o Remotion
  4.0.539 fixa versões com alerta. Na 4.0.551 ele já traz as corrigidas: apague os dois.
