# Qualidade: os portões e o que fazer quando um reprova

O que o projeto confere sozinho, a cada commit e no CI — e o que fazer quando uma
dessas conferências reprova. A regra por trás de todas: **o que pode ser medido
por máquina não fica a cargo da palavra do agente** (o portão consultivo do
`guia finish` teve 557 "ok" com 61 arquivos acima do limite; D-771).

## Portão de qualidade (o mesmo do CI)

Antes de declarar pronto, rode exatamente o que o CI roda, **pelo `backend/.venv`**
(sincronizado com `bin\bootstrap.ps1 -Dev`):

```bash
# backend
ruff check . && ruff format --check . && lint-imports && pytest
# frontend
npm run lint && npx tsc --noEmit && npx vitest run && npm run build
```

- **O portão num comando só: `python bin/portao.py`** (da raiz de qualquer worktree, que ele confere). Roda os oito passos acima pelo `backend/.venv`, com o pytest no nível antes do commit (`-m "not integration" -n 6`), para no primeiro que falhar e sai com o código dele; é o comando feito para o `delivery.gate.full` do `.guia/process.json`, que o `guia ship` roda sobre a árvore já commitada (D-1078).
- **Re-ship enxuto (D-1264):** quando um head deste PR já passou pelo portão completo e o delta até o HEAD é pequeno, `bin/portao.py` roda só o que o delta pode quebrar. A primeira linha diz qual rodou e por quê (`== Portão DELTA desde <sha> ...` ou `== Portão COMPLETO: <motivo>`), repetida antes da linha de reprovação; o código de saída segue igual. O CI roda a suíte inteira e segue juiz do merge. Detalhe em [Re-ship enxuto](#re-ship-enxuto-d-1264).
- **Não rode `npm run format`** (prettier `--write`): o CI não usa prettier e o comando reescreve o repositório inteiro.
- **Nunca declare verde pelo código de saída de um pipe** (`cmd | tail; echo $?` mostra o código do `tail`). Grave a saída num arquivo e leia, em `.guia/tmp/<D-NNN>/` (fora do git), nunca fora do worktree: o log fica órfão quando ele some (já sobraram 5 em `C:\DEV`).
- No Windows, `lint-imports > NUL` sai com 1 mesmo com todos os contratos KEPT (a impressão do `rich` em cp1252). Rode com `PYTHONUTF8=1` ou grave a saída em arquivo (em `.guia/tmp/<D-NNN>/`).
- **Confira o encoding depois de uma edição feita por agente**: tsc, eslint e vitest não pegam mojibake. O teste `tests/test_sem_mojibake_d668.py` pega — e, por ser pesado, fica fora do ciclo rápido: rode-o explicitamente (`pytest tests/test_sem_mojibake_d668.py`).

### Re-ship enxuto (D-1264)

Medido em 01/12: 9 re-ships depois de achado de auditoria, cada um com o portão completo (~19 min, um por vez nesta máquina). Regra e contrato em `bin/portao_delta.py`; testes em `backend/tests/test_portao_delta_*_d1264.py`.

**A base** é o último head **deste PR** que passou pelo portão completo:

1. `GUIA_GATE_MODE=full` → completo. Valor que não seja `delta` nem `full` → completo.
2. `GUIA_GATE_BASE=<sha>` (o Guia informa) → a base, se for um commit deste PR (`origin/main..HEAD`) que não passou só no delta; se não for, completo.
3. Sem a variável: o commit mais recente de `origin/main..HEAD` que está no `.guia/gate-passed.json` da árvore principal, com a mesma impressão dos comandos do `delivery.gate.full`. Passagem na `main` não serve: o primeiro ship do PR é sempre completo.
4. Passagem enxuta **não** vira base (deltas não se encadeiam; o teto vale para o acumulado desde o completo): o portão anota o modo de cada passagem em `.guia/gate-modos.jsonl` (só acrescenta linha, para dois worktrees não apagarem a anotação um do outro; vale a última de cada tree), e uma entrada com `"mode": "delta"` também não serve. Se a anotação de um delta verde falhar, o portão reprova. Base com o mesmo tree do HEAD não anota: o tree já passou no completo. Compara o tree (`<sha>^{tree}`), não o commit: um commit vazio sobre a base anotaria o tree dela como enxuto e o próximo ship rodaria completo sem precisar (D-1267).
5. Sem base, com a árvore suja (o diff não vê o que não foi commitado) ou com o `git diff` falhando → completo.

**Pequeno** é, desde a base: até **12 arquivos** e **400 linhas** (somadas + tiradas), só criados ou alterados, e nenhum destes:

- dependência: `package.json`, lockfile (`package-lock.json`, `*.lock`, `pnpm-lock.yaml`), `requirements*`, `pyproject.toml`;
- coleta e config de teste, lint ou build: `conftest.py`, `pytest.ini`, `setup.cfg`, `tox.ini`, `vitest.config.*`, `vite.config.*`, `tsconfig*`, `.eslintrc*`, `eslint.config.*`, `.importlinter`, `tailwind.config.*`, `postcss.config.*`;
- CSS de `frontend/src/` (D-1266): só o `npm run build` a passa pelo Tailwind e pelo PostCSS, e o delta não o roda;
- `.github/`, `bin/` (o próprio portão), `backend/app/migrations/`, `backend/openapi.json`, `.guia/locks/`;
- arquivo apagado ou renomeado (quem o importava não aparece no diff) ou binário;
- qualquer arquivo fora do que o delta sabe seguir: `.py` de `backend/app` e `backend/tests`, `frontend/src/`, `video-renderer/src/`, `docs/`, `changelog.d/` e os `.md` da raiz. O resto (ex.: `video-renderer/protocol/`, o worker Node, `theme.config.json`, scripts) roda completo.

**O que o delta roda**, na ordem do completo:

| Passo | Quando |
|---|---|
| `ruff check`, `ruff format --check`, `lint-imports` | o delta toca `backend/` |
| `pytest -m "not integration" -n 6` com a **camada de varredura** (todos os `test_*.py` da raiz de `backend/tests`: catracas de tamanho, docs, CI, travas) + os testes tocados + os que importam um arquivo tocado, por tabela (grafo de imports de `backend/app` e `backend/tests`) + os que **citam o nome** de um arquivo tocado | sempre |
| `npm run lint`, `npx tsc --noEmit`, `npx vitest related --run <tocados> <catracas de design>` | o delta toca `frontend/src/` ou `video-renderer/src/` (que o vitest do frontend importa pelo alias `@video-renderer`) |
| `npx vitest related --run …/tamanhoDeFuncao.test.ts <testes que citam um tocado>` | o delta não toca o frontend, mas um teste do frontend cita um arquivo tocado |
| `npx vitest run …/tamanhoDeFuncao.test.ts` | o delta não toca o frontend e nenhum teste dele cita um tocado |

- Não roda o lado que não foi tocado: ele não muda de resultado desde a base.
- Não roda o `npm run build`, que **pode** mudar de resultado com o delta: é o único passo que processa a CSS (um `@apply` inválido no `index.css` passa no lint, nos tipos e no vitest). Por isso CSS de `frontend/src/` e a config do Tailwind e do PostCSS rodam completo (D-1266). O que só o build ainda pegaria, o CI pega.
- Um `conftest.py` que importa **diretamente** um arquivo tocado leva a pasta inteira; por tabela, não (o da raiz importa a `fabrica_de_shorts`, e dela se chega a quase tudo: tocar `ciclo_corte.py` selecionava 553 de 559 arquivos; com a regra, 225).
- Acima de 400 arquivos de teste selecionados, o pytest roda o backend inteiro (a linha de comando passaria do limite do Windows).
- **Testes de acordo** leem o arquivo do outro lado pelo caminho, sem importá-lo (`ganchoDoShort.test.ts` lê `gancho_short.py`; `test_instrucao_json_d1018.py` lê `manualPrompt.ts`). Por isso entram os testes, dos dois lados, cujo texto cita o nome (com extensão) de um arquivo tocado.
- O que ainda escapar (um teste que monta o caminho sem escrever o nome do arquivo) o CI pega. Para forçar o completo: `GUIA_GATE_MODE=full`. Com o Guia 0.12, o ship pula o portão num tree que já passou (inclusive no delta): use `guia ship --rerun-gate`.

### Níveis de teste do backend (D-751)

O portão acima é o **suíte completo**: obrigatório antes de declarar pronto e o que o CI roda sempre. No dia a dia há níveis mais rápidos. Tempos medidos em 23-24/09/2026 nesta máquina (variam com a carga):

| Momento | Comando (em `backend/`) | Custo medido |
|---|---|---|
| Enquanto edita | `pytest --testmon` | 2 s sem mudança; 13 s mudando `hms_to_seg` (132 testes) |
| Antes de cada commit | `pytest -m "not integration" -n 6` | ~50 s (3.474 testes; ~2 min em série) |
| Ao fechar uma demanda e antes do push | `pytest` (em série) | ~5 min (3.516 testes) |

- **`integration` marca o teste pesado pelo recurso que ele usa**, não pelo nome: processo externo real (ffmpeg, worker Node, OpenCV), codificação de imagem, ou uma varredura que custa segundos. Teste novo com esse perfil nasce marcado. **Varredura rápida não se marca** (D-805): as catracas de tamanho custam menos de 1 s e, marcadas, ficavam fora do ciclo antes do commit.
- **O testmon só enxerga código Python executado.** Mudou `pyproject.toml` (contratos), `openapi.json`, script Node ou JSON de fixture: rode o suíte completo.
- A primeira `pytest --testmon` constrói a base local (`.testmondata`, fora do git) rodando tudo, em cerca de 7 min. `--testmon` não funciona com `-p no:cacheprovider`: o plugin lê opções do cache do pytest.
- **`-n 6` (pytest-xdist) só no ciclo antes do commit.** Com 6 processos, 4 rodadas seguidas passaram inteiras; com 4 ou 12 apareceram falhas. Dois testes conhecidos podem falhar por ambiente, não por defeito — se um deles falhar, rode de novo em série: `test_os_dois_robos_nunca_dividem_a_porta` (consulta portas e processos da máquina; D-737) e `test_o_app_continua_respondendo_enquanto_o_disco_apaga` (sensível à disputa de CPU; D-752). Falha em qualquer outro teste é real. O suíte completo e o CI seguem em série: os pesados não foram medidos em paralelo.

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
