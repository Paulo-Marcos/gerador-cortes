# Glossário do domínio

> Criado na D-667. Cada termo com o que ele **é**, onde **mora** no código e com
> o que ele **se confunde**. Conferido contra o código de 22/09/2026.
>
> Regra de uso: um conceito, uma palavra — em código, banco e tela. Ao criar um
> campo novo, confira aqui se o nome já quer dizer outra coisa.

## Entidades centrais

| Termo | O que é | Onde mora |
|---|---|---|
| **Projeto** | Uma live baixada e processada. Tem uma pasta própria em `projetos/<id>/`. | `models.Projeto`; ciclo em `domain/projeto/ciclo_projeto.py` (RN-01) |
| **Corte** | Um trecho proposto ou aprovado da live, definido por `inicio_seg`/`fim_seg` em tempo de **live**. | `models.Corte`; ciclo em `domain/corte/ciclo_corte.py` (RN-04) |
| **Metadado** | O texto e a capa de publicação de um corte (título, descrição, tags, thumbnail). Um por corte. | `models.MetadadoCorte` |
| **Short** | Um vídeo vertical tirado de um corte. Seus tempos estão no espaço do **bruto**, não da live (RN-08). | `models.Short` |
| **Cadeia da análise** | O que a live baixada percorre sozinha: Claude, Gemini e os trechos dos cortes novos (RN-61). A tela a chama só de "análise". | `Projeto.cadeia_da_analise`; `domain/projeto/cadeia_da_analise.py` |
| **Bruto** | O clip do corte já cortado da live, sem filtro nem cenas (`clip_raw_*.mkv`). É a base do render final e dos shorts, e é o que a Pós toca. **Não** é a tela de corte, que mostra a live inteira, com os trechos removidos ainda à vista. | `services/export_bruto.py`; `Corte.arquivo_clip_path` |
| **Parecer da sincronia** | O que o app concluiu da sincronia da webcam num bruto pronto, corrigido ou não. "No tempo" só com a **medição do bruto**, que compara a boca com a voz no próprio vídeo; a **medida da live** é outra, e só diz se achou atraso (RN-56). | `domain/projeto/parecer_da_sincronia.py`; `Corte.medicao_do_bruto`, `Corte.conferencia_do_bruto` |
| **Conferência da legenda** | A comparação entre o tempo da legenda queimada no short e o da **voz** (RN-58). Não fala da voz contra a imagem, que é o ajuste de áudio do corte. | `ConferenciaDaLegenda`; `domain/short/conferencia_da_legenda.py` |
| **Assunto (da live)** | Um intervalo da live em que se fala da mesma coisa, com título e resumo, achado pela IA (RN-75). Juntos, em ordem, são o **mapa de assuntos**. **Não** é o tema, que junta lives, nem o corte, que é o que se publica. | `models.AssuntoDaLive`; `domain/projeto/assuntos_da_live.py` |
| **Tema** | O assunto de um vídeo futuro, que junta passagens de lives diferentes. É do canal e nasce quando a primeira passagem é guardada (RN-60). **Não** é o tema visual do canal (cores e fontes do render) nem o tema claro ou escuro do app. | `models.Tema`; `domain/passagem/passagem_guardada.py` |
| **Passagem guardada** | Um intervalo da live copiado para um tema: link, data, tempos, fala e a anotação do porquê (RN-60). Não depende do corte de onde saiu. **Não** é trecho: trecho, na tela, é o desvio, que sai do corte. | `models.PassagemGuardada`; `services/passagens.py` |
| **Montagem** | O roteiro de um vídeo feito das passagens de um tema: quais, em que ordem, que pergunta cada uma responde e o papel dela na história (RN-66). Guarda cópias, não aponta para as passagens. Gera um **vídeo montado**. | `models.Montagem`; `domain/passagem/montagem.py`; `services/montagens.py` |
| **Resumo da live** | A montagem que a IA começou, com os melhores momentos de uma live só (RN-93). Depois de pronta, edita-se como qualquer outra. **Não** é o resumo do corte, que é o texto da IA sobre ele. | `Montagem.resumo_da_live`; `domain/passagem/resumo_da_live.py`; `services/resumo_da_live.py` |
| **Vídeo montado** | O projeto que nasce de uma montagem: um vídeo só, com as passagens emendadas, e um corte aprovado do começo ao fim. Não é uma live: não tem endereço no YouTube, e não se analisa nem se baixa de novo (RN-69). | `Projeto.montagem`; `domain/passagem/video_montado.py`; `services/video_da_montagem.py` |
| **Canal** | A identidade que publica: handle, nome, crédito, tema, mascote e skills editoriais. Uma pasta por canal (banco de dados e mídias) e as suas linhas no `settings.db` (identidade, skills e ajustes). | `instance/channels/<id>/`; `settings.db`; `domain/canal/identidade.py` (`Canal`, `Paleta`); `services/channels.py` (`identidade_do_canal_ativo`); ver ADR-0012 |
| **Canal-fonte** (da live) | O canal do YouTube de onde a live veio. **Não** é o Canal, que publica os cortes: o crédito vai para a fonte. Vem do formulário, do ranking ou, na falta dos dois, do yt-dlp no download (D-714). | `Projeto.canal_origem`; `services/ingestao.py` (`_canal_da_live`) |

## Os termos que se confundem

### Trecho, desvio, bloco, segmento, região

São cinco ideias diferentes que o código e a tela às vezes chamam pelo mesmo nome.

| Termo | O que é | Onde mora | Não confundir com |
|---|---|---|---|
| **Desvio** | Um intervalo que **sai** do corte (silêncio, erro, trecho sem graça). A **tela chama de "trecho"**. | `Corte.desvios`; `domain/corte/segment_calculator.py` | bloco (desvio decide o que sai; bloco decide a ordem do que fica) |
| **Bloco** | Um pedaço do corte na **ordem de exibição**: a lista de blocos é a EDL do corte. Lista vazia = ordem cronológica. | `Corte.arranjo_blocos`; `domain/corte/arranjo_blocos.py` | desvio (os dois se compõem: cada bloco é subtraído dos seus desvios) |
| **Segmento (do short)** | Um pedaço do **bruto** que entra no short, na ordem que o operador escolheu. Lista vazia = janela única. | `Short.segmentos`; `domain/short/segmentos_short.py` (RN-09) | segmento detectado |
| **Segmento detectado** | Um corte de cena achado automaticamente (PySceneDetect) no bruto do corte. Só uma sugestão. | `Corte.segmentos_detectados` | segmento do short |
| **Região (de layout)** | Um intervalo de **tempo** do corte com um modo de exibição: `full` ou `compartilhada`. Gravado no tempo do **bruto**; na troca do bruto, segue o trecho da live (RN-72). | `layout_youtube.regioes`; `domain/corte/youtube_layout.py` | região do quadro |
| **Região (do quadro)** | Uma **área** do vídeo de origem com nome (a facecam, a tela compartilhada), recortada e recolocada num slot. | presets de palco; `domain/short/palco_short.py` (`Recorte.regiao`) | região de layout |

### Pronto, agendado, no ar

| Termo | O que é | Onde mora |
|---|---|---|
| **Pronto** (contagem de cortes) | Passou pela Revisão: tem vídeo, título e capa, ou já subiu. É a mesma regra no mapa, na coluna dos cortes e na etapa Revisão. Muda só de quem se conta: o mapa conta os cortes à vista (a busca e o filtro "No ar" o reduzem), e a etapa Revisão, os aprovados. O selo do topo responde outra coisa, quanto **falta para o lote**. | `lib/statusDoCorte.ts` (`passouPelaRevisao`); `prontidaoPublicacao.ts` |
| **Agendado** | Está no YouTube com data que ainda não chegou: tem link, mas ninguém o vê. O envio grava o link e a data juntos, então o link sozinho não prova que está no ar. | `lib/statusDoCorte.ts` (`estaAgendado`) |
| **No ar** | Está no YouTube e a data passou, ou nunca houve. Data ilegível conta como no ar. | `lib/statusDoCorte.ts` (`estaNoAr`); `domain/publicacao/agendamento.py` (`ja_esta_no_ar`) |

### Os três ganchos

| Termo | O que é | Onde mora |
|---|---|---|
| **`frase_gancho`** (do corte) | O ponto de entrada mais forte do argumento, proposto pela análise: a borda editorial de início do corte. | `Corte.frase_gancho_hms`, `frase_gancho_texto` |
| **`gancho`** (do short) | A frase de curadoria da IA ("qual é a graça deste trecho"). Também vira a **descrição do post** publicado. | `Short.gancho` |
| **`gancho_tela`** (do short) | O cartão de 4 a 7 palavras na **abertura** do short, que segura o dedo no feed. A aparência herda do preset; o texto nunca (RN-12, RN-13). | `Short.gancho_tela`; `domain/short/gancho_short.py` |

O `gancho` alimenta o gerador do `gancho_tela`, mas não são a mesma frase. E o
`gancho_tela` **não é uma cena**: cena é texto em qualquer momento, N vezes; o
gancho é um só, ancorado no zero.

### Palco, recorte e slot

| Termo | O que é | Onde mora |
|---|---|---|
| **Palco** | A composição do quadro final: um fundo próprio com as regiões do vídeo coladas em slots. Troca "cópia de pixel da live" por "recomposição". | `domain/short/palco_short.py`; `Corte.palco_padrao` |
| **Recorte** | Uma região do quadro com destino definido: **de onde sai** (o crop, vindo do preset do canal) e **para onde vai** (o slot, vindo do modelo). | `domain/short/palco_short.py` (`Recorte`) |
| **Slot** | O lugar no quadro final onde um recorte é colado. Muda entre 16:9 e 9:16; o crop não. | `domain/short/palco_short.py` (`Slot`) |
| **Palco padrão** | O palco que os shorts herdam **ao vivo** (RN-11): o do corte, senão o da live, senão o do canal (RN-81). | `Corte.palco_padrao`, `Projeto.palco_padrao`, `palco_padrao_do_canal` no `settings.db`; `services/palco_padrao.py` |

### Fire e candidato a shorts

| Termo | O que é | Onde mora |
|---|---|---|
| **Fire** | Um julgamento sobre o **corte inteiro**: "este é dos bons". Muda a moldura da capa e o que a limpeza preserva (RN-15). | `Corte.is_fire` (D-713; antes no metadado) |
| **Candidato a shorts** | Uma aposta sobre **um trecho** do corte, independente do Fire (RN-14). | `Corte.candidato_shorts` (D-713) |

### Cena

| Termo | O que é | Onde mora |
|---|---|---|
| **Cena** | Um card de texto sobre o vídeo (Remotion) em qualquer momento do corte. | `Corte.cenas_remotion`; `services/cenas_remotion.py` |

### Nomes históricos no código

Dois nomes do código dizem menos (ou mais) do que o conceito. A conversa usa o
termo da esquerda; o código fica como está até alguém mexer ali por outro
motivo — renomear só pelo nome mexeria em banco, API e tela sem mudar nada do
que o campo faz (D-715).

| Termo | Nome no código | O que o nome esconde |
|---|---|---|
| **Layout horizontal** | `Corte.layout_youtube`, `Projeto.layout_youtube_padrao`; `domain/corte/youtube_layout.py` | Não é só do YouTube: o mesmo MP4 horizontal vai também ao TikTok. É o arranjo do vídeo deitado — regiões `full`/`compartilhada`, fundo, placa. Não confundir com o **palco** do short (vertical). |
| **Gancho** (do short) | `Short.gancho` | Além da frase de curadoria, é a **descrição do post** publicado (ver "Os três ganchos"). Por isso nunca foi reaproveitado para o texto em tela, que ganhou a coluna própria `gancho_tela`. |

## Travas protegem funcionalidades, não contextos

As travas de `.guia/locks/registry.yaml` protegem **funcionalidades homologadas**
(um comportamento que foi validado e não deve regredir sem aviso), não os
contextos do [mapa](mapa-de-contextos.md). Um arquivo pode estar em várias
travas, e um contexto inteiro pode não ter nenhuma. Trava não é fronteira de
arquitetura: as fronteiras são verificadas pelo import-linter (D-662) e pelo
ESLint (D-663).
