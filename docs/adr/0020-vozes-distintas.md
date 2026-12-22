# ADR-0020: As vozes da identidade se distinguem entre si

- **Status:** Aceito
- **Data:** 2026-12-22 (decisão do dono em 2026-12-22, vendo o antes e o depois nos três temas)
- **Decisores:** Paulo Marcos
- **Relacionado:** [ADR-0019](0019-identidade-em-tres-temas.md) (complementado, não substituído),
  [docs/design/IDENTIDADE.md](../design/IDENTIDADE.md) §6

## Contexto

O ADR-0019 deu uma voz a cada cor e mediu cada uma contra o fundo (4,5:1). No uso, o roxo, o verde e o laranja
pareceram claros demais e os estados se confundiam. A medida explica: as vozes eram pastéis de mesma luz. Na
Ardósia, `info` e `ok` ficavam a 0,054 em OKLab, e `info` a 0,032 do neutro de marca. O contraste WCAG compara
só luz, então não via o problema.

## Decisão

1. **A distância entre as vozes também é regra**, medida em OKLab nos três temas, para a visão comum e para
   protanopia, deuteranopia e tritanopia. Os pisos moram no `vozesDistintas.test.ts`.
2. **Muda a força, não a família da cor.** As vozes ganham croma e luzes diferentes; o destaque continua roxo na
   Ardósia e na Névoa e dourado no Cinza 18%. As superfícies, o texto e a `onda` não mudam.
3. **O valor muda no `tokens.css`**, nunca na tela.

## Consequências

- O destaque e os estados pesam mais que na paleta de origem, que pedia "destaque visível sem cor forte".
- O piso de 4,5:1 deixa pouco espaço: na Ardósia as vozes têm de ser claras, e no Cinza 18%, quase pretas. Por
  isso o Cinza tem os menores pisos de distância, e o laranja do Fire fica perto do dourado do destaque.
- A cor segue sem ser a única pista: forma e palavra acompanham o estado.

## Alternativas consideradas

- **Só escurecer as cores.** Descartada: na Ardósia derruba o texto abaixo de 4,5:1 e não separa uma da outra.
- **Mudar as superfícies para abrir espaço.** Descartada: o fundo é o que o dono aprovou no ADR-0019.

## Gatilho de revisão

Uma voz nova, uma superfície nova, ou um par que se confunda no uso apesar de passar no teste.
