# Horários de publicação: fontes e limites

De onde sai a sugestão de horários de cada rede (RN-86) e até onde ela vale. A ordem de força
é: o desempenho do próprio canal, a grade do público que o operador gravou, a grade de fábrica (só
no YouTube, onde foi lida, num canal de tarde e noite) e os estudos externos.

**Como foi lido:** em 27/12/2026, pelos trechos que a busca devolve das páginas de origem, e não
pelas páginas inteiras. Os números dos estudos estão em
`backend/app/domain/publicacao/estudos_de_horario.py`; mudou a fonte, mudam os dois.

## O que as plataformas dizem

| Rede | O que diz | Fonte |
|---|---|---|
| YouTube | A hora de publicar não tem efeito conhecido no longo prazo; pode ajudar as primeiras views. Crescer não tem relação com o tempo entre envios. | [Ajuda 141805](https://support.google.com/youtube/answer/141805) |
| YouTube | No máximo 3 avisos de vídeo novo por canal em 24 horas. Mais de 3 vídeos "num período curto" pode suspender os avisos por 24 horas; o YouTube não diz quanto é curto. | [Ajuda 7389684](https://support.google.com/youtube/answer/7389684) |
| Instagram | Entre quem mais cresce, 10 ou mais Reels por mês. Página antiga. | [FAQ para criadores](https://creators.instagram.com/faq) |
| TikTok | Não achamos recomendação oficial de horário. | — |

O teto de 3 avisos vale com qualquer espaçamento: quem publica 8 vídeos num dia tem ao menos 5 sem
aviso. Espalhar serve para um vídeo não disputar com o outro e para o canal ter dado de mais horas.

## O que os estudos dizem

| Rede | Horas | Amostra | Limite |
|---|---|---|---|
| YouTube, longo | Manhã e começo da tarde; domingo às 10h na frente | [Buffer](https://buffer.com/resources/best-time-to-post-on-youtube/), 1,8 milhão de vídeos, julho de 2026 | Mede engajamento mediano, e não views |
| YouTube Shorts | 16h, 18h e 19h; sexta na frente | o mesmo | o mesmo |
| TikTok | 18h às 23h | [Buffer](https://buffer.com/resources/best-time-to-post-on-tiktok/), 7,1 milhões de posts | O primeiro lugar de cada dia se espalha (segunda 13h, terça 6h, domingo 9h); a Sprout aponta terça a quinta, 14h às 18h |
| Instagram, Reels | 18h às 23h; quarta e quinta na frente | [Buffer](https://buffer.com/resources/when-is-the-best-time-to-post-on-instagram/), 9,6 milhões de posts | Estudos anteriores da própria Buffer apontam 15h e 18h |

São médias do mundo inteiro, de contas de todo tipo. Servem de direção para quem ainda não tem
dado próprio, e nada mais.

## O que a conta do canal enxerga

No YouTube ela usa as views dos primeiros 28 dias (RN-65); no Instagram, as dos primeiros 7
([RN-87](desempenho-dos-reels.md)). Cada rede só se compara com ela mesma. No TikTok o app ainda
não lê o desempenho.

Ela só conclui quando a diferença é grande. Em canais simulados com dois horários e 4 vídeos em
cada um por dia, variando juntos dentro do bloco:

| Diferença real | 60 dias de publicação | 120 dias |
|---|---|---|
| nenhuma | 0% dos canais concluem algo | 0% |
| 20% | 2% | 8% |
| 50% | 28% | 72% a 81%, conforme o histórico anterior |

São 200 a 400 canais por célula, com views lognormais (dispersão de 0,8 por vídeo e 0,4 por bloco, em
logaritmo). Num canal de verdade os números mudam com a dispersão das views. "Sem diferença clara"
quer dizer que a amostra não separa os horários, e não que eles são iguais.

Relação não é causa: tema, título e duração também pesam, e o operador pode ter escolhido o melhor
corte para o melhor horário. Hora nunca usada não tem dado; não é hora ruim.

## O que a sugestão dos longos custa

Oito longos a cada 90 min não deixam vaga para os extras da fila grande, que ficam a 60 min dos
outros vídeos (RN-84). Com os horários de fábrica (12:00 e 18:00, quatro em cada), a fila grande
sobe até 12 por dia; com os sugeridos, fica em 8. O cartão mostra os dois números antes do clique.
Nas outras redes o limite não muda.
