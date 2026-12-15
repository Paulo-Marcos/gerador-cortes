# Design do CutCut

A fonte do visual. A decisão está no [ADR-0019](../adr/0019-identidade-em-tres-temas.md).

| O quê | Onde |
|---|---|
| **A identidade:** os três temas, a voz de cada cor, a letra, a forma, a fita e a agulha | [IDENTIDADE.md](IDENTIDADE.md) |
| Os valores exatos | [`frontend/src/styles/tokens.css`](../../frontend/src/styles/tokens.css) e [`frontend/tailwind.config.ts`](../../frontend/tailwind.config.ts) |
| O comportamento dos componentes, o conteúdo das telas e as catracas | [DIRECAO.md](DIRECAO.md) (a Sala escura; a aparência de lá foi substituída) |
| A auditoria da Sala escura (H-25): blur por tela e desempenho do editor | [aceitacao.md](aceitacao.md) |
| Todos os componentes, vivos, nos três temas | a rota `/upgrade/kit` do app |

Onde o código e a IDENTIDADE divergirem, vale a IDENTIDADE; mude-a por um ADR novo, não em silêncio.
