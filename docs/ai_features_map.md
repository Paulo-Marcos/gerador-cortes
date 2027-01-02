# Mapeamento de Funcionalidades de IA (Claude e Gemini)

Este documento descreve quais áreas do **CutCut** fazem requisições de IA, para facilitar a manutenção e o entendimento de como as chamadas a LLMs são roteadas.

As funcionalidades abaixo aceitam **Claude** (via Claude CLI, assinatura do Claude) ou **Gemini** (via Antigravity CLI, assinatura do Google) como provedor. Quem atende cada etapa é escolha do canal (RN-89), e a interface oferece a outra num clique. Nenhum dos dois usa chave de API: cada um roda o CLI oficial já logado na máquina. Isso reduz a chance de ficar parado por limite de uso de um deles.

## 1. Visão Geral da Arquitetura de IA

Cada caso de uso de IA mora no service do agregado dono dele (a análise, o corte, os metadados, os shorts, as capas): ele monta o contexto, pede à IA e grava o resultado (D-695). A IA é uma **ferramenta** que eles chamam: `backend/app/services/claude_ia.py`, que apesar do nome serve os dois provedores e não importa nenhum service — a catraca de ciclos (`tests/test_ciclos_de_import_d695.py`) reprova se voltar a importar.

A interface da ferramenta é `gerar_json` e `gerar_texto` (mais `registrar_skill_usada`, que loga qual skill rodou). As duas recebem `provider: ProviderIA` (`"claude" | "gemini"`), montam um `PedidoIA` e o entregam à porta `GeradorIA` (`backend/app/domain/compartilhado/gerador_ia.py`). A escolha do provider fica num lugar só, `gerador_para` (`backend/app/infrastructure/gerador_ia.py`), que devolve um dos adaptadores:
- **Claude** (`GeradorClaudeCli`): `backend/app/infrastructure/claude_cli_client.py`. A skill vai como expertise do CLI.
- **Gemini** (`GeradorAntigravityCli`): `backend/app/infrastructure/antigravity_cli_client.py`, que roda `agy -p` com o prompt pela entrada padrão (`stream-json`). A skill vai como expertise. A skill escolhe só a **faixa** (pesado, médio, rápido); que modelo do Claude e do Gemini atende cada faixa é a configuração do canal em Canais → Aplicação → Modelos de IA (`services/canal/modelos_ia.py`, padrões em `domain/compartilhado/modelos_ia.py`), junto com o modelo de imagem da API do Gemini (D-924). Nenhum outro arquivo escreve nome de modelo: `test_modelos_ia_d924.py` reprova.

**Pré-requisito do Gemini:** instalar o Antigravity CLI e rodar `agy` uma vez no terminal para logar com a conta Google. Cada chamada consome ~37 mil tokens fixos da cota (prompt de sistema do agente) além do prompt. A geração de **imagem** da capa continua no `gemini_client.py` (API), porque o `agy` não devolve imagem.

**Termos do Antigravity:** usar o login dele em ferramenta de terceiros dá banimento. O backend só executa o binário oficial `agy`; nunca extrair o token nem chamar os servidores do Google por fora.

**A IA de cada etapa (RN-89):** `services/canal/ia_por_etapa.py`. Rota e service recebem `provider: ProviderIA | None = None`; quando ninguém escolheu, `ia_por_etapa.escolher(Etapa.X, provider)` devolve a do canal. É o único lugar que decide, e `tests/test_ia_por_etapa.py` reprova quem escrever o nome de uma IA como valor padrão. A escolha se lê e se grava em `GET` e `PUT /api/editorial-skills/ias-por-etapa`.

**A outra de reserva (RN-90):** o que roda sozinho passa para a outra IA quando a da etapa está fora. O service que pode ser disparado sem IA leva o decorador `@ia_por_etapa.com_troca(Etapa.X)`, que lhe entrega o `provider` já resolvido; a rota que devolve quem atendeu usa `ia_por_etapa.atender`. Só decore a função que grava depois da última resposta da IA, porque a troca a roda inteira de novo.

| Etapa | Chave | De fábrica | Dispara sozinha |
|---|---|---|---|
| Análise da live | `analise` | as duas | ao baixar a live |
| Trechos a remover | `trechos` | a que propôs o corte | depois da análise |
| Assuntos da live | `assuntos` | Claude, com o Gemini de reserva | no fim da análise |
| Resumo da live | `resumo_da_live` | Claude | não |
| Nota do bruto | `avaliacao_do_bruto` | Claude | ao fim do bruto |
| Cenas | `cenas` | Claude | ao fim do bruto |
| Metadados e capítulos | `metadados` | Claude | junto com o primeiro bruto |
| Prompt da thumbnail | `thumbnail` | Claude | não |
| Capa do TikTok | `capa_tiktok` | Claude | depois do prompt da thumbnail |
| Propor shorts | `shorts` | Claude | ao fim do bruto do Fire |
| Gancho do short | `gancho` | Claude | não |
| Post do short | `post_do_short` | Claude | no Finalizar |
| Prompt da capa do short | `capa_do_short` | Claude | não |
| Padrões de thumbnail | `padroes_de_thumbnail` | Claude | não |
| Sentimento do ranking | `sentimento` | Claude | uma vez por dia |
| Tradução das novidades | `novidades` | Claude | não |

Fora da escolha: o ajuste de uma cena, que segue a IA que gerou o plano (RN-40), e a imagem da capa, que só a API do Gemini desenha.

O router (`backend/app/routers/claude_ia.py`, montado em `/api/claude`) valida `provider` como `Literal`: um valor desconhecido devolve 422 em vez de cair em silêncio no Claude.

## 2. Mapa de Funcionalidades

### 2.1 Análise da live (cortes)
- **Descrição**: analisa a transcrição da live inteira e propõe os cortes (início/fim, título, tema), encadeando o refazer-transcrição e, em segundo plano, a geração de trechos a remover dos cortes novos com o mesmo provedor, ou com o que o canal fixou para os trechos (D-976, RN-89, `services/depois_da_analise.py`).
- **Dispara sozinha** no fim da transcrição, com as IAs da etapa e os trechos em seguida (RN-61): `services/cadeia_da_analise.py`; na tela, `features/cadeia-da-analise/`. Acompanhar e repetir: `/api/projetos/{projeto_id}/cadeia`
- **Rota** (uma IA, a pedido): `POST /api/claude/projeto/{projeto_id}/analisar?usar_diarizacao=&provider=`
- **Service**: `AnaliseService.analisar_via_claude` → `ClaudeIaService.gerar_cortes` / `_gerar_cortes_em_lote`
- **Hook**: `useAnalisarComDiarizacao` (`frontend/src/hooks/useDiarizacao.ts`)
- **UI**: `AnaliseIaModal.tsx`

### 2.2 Trechos a remover (desvios)
- **Descrição**: aponta, dentro de um corte, os trechos que fogem da tese central e devem sair.
- **Rota**: `POST /api/claude/corte/{corte_id}/gerar-trechos?provider=`
- **Service**: `CorteService.gerar_trechos_via_claude` → `ClaudeIaService.gerar_desvios`
- **Hook**: `useGerarTrechosClaude` (`frontend/src/hooks/useEditor.ts`)
- **UI**: `RightTabsPanel.tsx` (Fase 1 do Editor)

### 2.3 Cenas (roteiro visual do Remotion)
- **Descrição**: gera as cenas sobrepostas ao corte (cards, citações, ênfases) renderizadas no Remotion.
- **Rota**: `POST /api/claude/corte/{corte_id}/gerar-cenas?provider=`
- **Service**: `ClaudeIaService.gerar_cenas_via_claude` → `_gerar_cenas`
- **Hook**: `useGerarCenasClaude` (`frontend/src/hooks/useEditor.ts`)
- **UI**: `CenasPanel.tsx` (Fase 2 do Editor)

### 2.4 Metadados (título e descrição)
- **Descrição**: produz título, descrição e tags para publicação no YouTube.
- **Rota**: `POST /api/claude/corte/{corte_id}/gerar-metadados?provider=`
- **Service**: `MetadadosService.gerar_metadados_via_claude`
- **Hook**: `useGerarMetadadosClaude` (`frontend/src/hooks/useEditor.ts`), usado no fluxo do editor; a tela de metadados tem a própria mutation dentro de `MetadataCard.tsx`
- **UI**: `MetadataCard.tsx`

### 2.5 Prompt da thumbnail
- **Descrição**: escreve o prompt de imagem da capa a partir do conteúdo do corte.
- **Rota**: `POST /api/claude/corte/{corte_id}/gerar-prompt-thumbnail?provider=`
- **Service**: `MetadadosService.gerar_prompt_thumbnail_via_claude`, que ao gravar encadeia a arte da capa do TikTok (D-525)
- **Hook**: mutation local em `MetadataCard.tsx` (`generatePromptThumbnailClaude`)
- **UI**: `MetadataCard.tsx`

### 2.6 Avaliar o bruto
- **Descrição**: lê o bruto com as emendas marcadas e devolve nota, veredito e apontamentos. Roda sozinha ao fim de cada geração de bruto e sob demanda no painel.
- **Rota**: `POST /api/avaliacao-bruto/corte/{corte_id}?provider=`
- **Service**: `ClaudeIaService.avaliar_bruto_via_claude`
- **UI**: `AvaliacaoBrutoPanel.tsx` (editor)

### 2.7 Propor shorts
- **Descrição**: lê a transcrição do bruto de um Fire e propõe os trechos verticais.
- **Rota**: `POST /api/shorts/corte/{corte_id}/sugerir?provider=`
- **Service**: `shorts.sugerir_shorts` (`services/shorts.py`)
- **UI**: sem botão hoje — dispara no fim do bruto. O `sugerirAgora` do `shortsApi` não tem tela.

### 2.8 Gancho da abertura do short
- **Rota**: `POST /api/shorts/{short_id}/ganchos?provider=`
- **Service**: `shorts.sugerir_ganchos`
- **UI**: `GanchoModal.tsx`

### 2.9 Post do short (título, descrição, hashtags)
- **Rota**: `POST /api/shorts/{short_id}/post/gerar?provider=`
- **Service**: `metadados_short.gerar_post`
- **UI**: `PostModal.tsx`. O Finalizar escreve sozinho, pela IA da etapa: ali não há botão.

### 2.10 Prompt da capa do short
- **Rota**: `POST /api/shorts/{short_id}/capa/prompt?provider=`
- **Service**: `capa_short.gerar_prompt` → `_escrever_prompt_da_capa`
- **UI**: `CapaModal.tsx`

### 2.11 Etiqueta e arte da capa do TikTok
- **Rotas**: `POST /api/shorts/corte/{corte_id}/capa-tiktok?provider=` (etiqueta) e `POST /api/shorts/corte/{corte_id}/capa-tiktok/prompt?provider=` (arte)
- **Services**: `capa_tiktok.sugerir_etiqueta` e `capa_tiktok.gerar_prompt_da_arte` → `_escrever_prompt_da_arte`
- **UI**: `CapaTikTokSlot.tsx`

### 2.12 Padrões de thumbnail
- **Descrição**: lê as capas melhor avaliadas e propõe ajuste na skill do capista. Não tem skill editorial no banco: os modelos saem da faixa do prompt utilitário (`prompts_utilitarios.modelos_do_prompt`).
- **Rota**: `POST /api/avaliacoes-thumbnail/padroes?provider=`
- **Service**: `PadroesThumbnailService.analisar` → `_ler_padroes`
- **UI**: `ThumbnailPadroesPage.tsx`

### 2.13 Trechos de todos os cortes
- **Descrição**: roda a geração de trechos a remover em cada corte do projeto, em segundo plano, só acrescentando aos já marcados.
- **Rota**: `POST /api/cortes/projeto/{projeto_id}/analisar-desvios-todos?provider=`
- **Service**: `CorteService.analisar_desvios_todos_impl` → `CorteService.gerar_trechos_via_claude` por corte
- **UI**: `ProjetoDetalhePage.tsx` (barra de utilitários, `<MenuDeIa />`)

### 2.14 Assuntos da live
- **Descrição**: separa a live em assuntos, com título, resumo e tema sugerido, para o mapa do editor (RN-75). Uma chamada, na faixa média.
- **Dispara sozinha** no fim da análise automática da live nova; na antiga, pelo "Gerar assuntos" do editor
- **Rota**: `GET` e `POST /api/projetos/{projeto_id}/assuntos`
- **Service**: `services/assuntos_da_live.py` (`gerar`); skill e scaffold `assuntos-expert` e `assuntos`, editáveis em Canais
- **UI**: `features/editor/assuntos/AssuntosDaLive.tsx`

### 2.15 Resumo da live
- **Descrição**: escolhe os melhores momentos da live inteira e entrega o roteiro na montagem, com ordem, pergunta e papel (RN-93). Uma chamada, mais uma se a resposta for recusada; na live que não cabe numa só, uma por parte e a final.
- **Rota**: `GET` e `POST /api/projetos/{projeto_id}/resumo-da-live`, em segundo plano
- **Service**: `services/pedido_do_resumo.py` (`pedir`) e `services/resumo_da_live.py` (`gerar`); skill e scaffold `resumo-da-live-expert` e `resumo-da-live`, editáveis em Canais
- **UI**: `features/projeto-detalhe/FaixaDoResumo.tsx`

### 2.16 Sentimento do ranking e novidades
- **Descrição**: a nota dos comentários no ranking de lives (`services/sentimento_do_ranking.py`, em lote, no fundo) e a tradução do que mudou no app (`services/novidades.py`). Sem botão de IA: usam sempre a da etapa.

---

## 3. Marcador de quem gerou

Cada resultado mostra o selo `<SeloDeProvider />` com quem o produziu. A origem vem de três lugares, em ordem de confiança:

1. **Gravada na própria entidade**: `Corte.origem_analise` (o provider da análise) e o campo `origem` de cada desvio.
2. **Modelo gravado no registro**: a avaliação do bruto guarda o modelo que atendeu; `provider_do_modelo` traduz (`gemini-*` → Gemini).
3. **Telemetria** (`GET /api/claude/telemetria/ultima-geracao?etapa=&corte_id=&short_id=`): para metadados, cenas, post, gancho e capas, que não guardam a origem. É best-effort — sem registro, a tela fica **sem selo**, nunca com um selo chutado.

A telemetria grava `short_id` desde a D-608: sem ele, dois trechos do mesmo corte mostrariam o selo um do outro.

---

## 4. Como adicionar uma nova chamada de IA

1. Crie a rota em `backend/app/routers/claude_ia.py` com o query param `provider: ProviderIA | None = None` e o `response_model` da resposta (D-722: o `response_model` filtra — campo fora dele não chega à tela).
2. No service do agregado dono do caso de uso (e não no `claude_ia`), monte o prompt e chame `gerar_json` ou `gerar_texto` do `claude_ia`, resolvendo a IA logo na entrada com `ia_por_etapa.escolher(Etapa.X, provider)` (etapa nova: declare-a em `domain/compartilhado/ia_por_etapa.py` e dê nome e descrição em `services/canal/ia_por_etapa.py`) e **repassando `provider` por todos os métodos intermediários**. O `claude_ia` é a ferramenta: ele não importa service nenhum. Métodos estáticos não enxergam variáveis do método que os chamou (rode `ruff check`: o F821 pega o esquecimento).
3. Rode `npm run gen:api` (em `frontend/`) e adicione a chamada no cliente da feature — as gerações de IA moram em `frontend/src/features/ia/api/geracao.ts` —, sobre o cliente gerado (`@/shared/api`). O `lib/api.ts` não recebe mais chamadas (D-722).
4. Crie a mutation passando o `provider` como `variables`, e derive o provedor em voo com `providerEmVoo` (`frontend/src/lib/providerIa.ts`).
5. Na tela, use `<AcaoDeIa />` (`frontend/src/components/ui/acao-de-ia.tsx`): a ação é dita uma vez ("Regerar metadados") e o provedor é escolhido por ícone, Claude ou Gemini. Nunca repita o verbo em dois botões.
   - `etapa` diz qual é a etapa (RN-89): o botão destaca a IA que o canal escolheu para ela. O disparo automático e o clique simples chamam `mutate(undefined)`, sem `provider`; só o clique numa IA pelo nome o manda.
   - `rotulo` é o texto visível; `descricao` é a ação completa, lida por leitor de tela e no tooltip ("Regerar metadados com o Gemini") — use quando o rótulo visível for curto.
   - Enquanto gera, os dois provedores travam: só o que está em voo gira.
   - Coluna estreita: `apenasProvedores` e a legenda acima (veja `CapaTikTokSlot.tsx`), em vez de deixar o texto virar reticências.
   - Barra só de ícones: `<MenuDeIa />`, que abre as duas opções a partir do ícone da ação.
