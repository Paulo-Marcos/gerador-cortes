# ADR-0019: Identidade em três temas: Ardósia, Névoa e Cinza 18%

- **Status:** Aceito
- **Data:** 2026-12-15 (decisão do dono em 2026-12-15)
- **Decisores:** Paulo Marcos
- **Relacionado:** D-1289 (a implementação), [ADR-0018](0018-sistema-de-design-sala-escura.md) (substituído em
  parte), [docs/design/IDENTIDADE.md](../design/IDENTIDADE.md) (a regra de uso)

## Contexto

A Sala escura (ADR-0018) deu ao app um sistema: tokens num arquivo só, componentes únicos e catracas. Mas o
dono não se reconheceu nela. Em nove rodadas de desenho no canvas, recusou o contraste alto, o claro bege e o
claro branco demais, e pediu cor para jornadas longas, destaque visível sem cor forte e precisão intacta onde
se alinha áudio e se corta trecho.

Na Sala escura a mesma luz (íris e feixe) marcava coisas diferentes: onde a pessoa está, o que está
selecionado, a ação primária e a palavra do título. Com tudo aceso, nada chamava.

## Decisão

1. **Três temas:** Ardósia (escuro, padrão), Névoa (claro) e Cinza 18% (meio-tom). O Auto alterna entre os
   dois primeiros.
2. **Cada cor tem uma voz.** O destaque aponta a decisão que é do operador; o azul, o trabalho do app; o
   neutro, a posição e a seleção; verde é pronto e vermelho é falha.
3. **Barlow** e **Roboto Mono** no lugar de Plus Jakarta Sans e JetBrains Mono.
4. **Papel e ferramenta, não vidro e luz:** cantos de 4 a 10 px, sem aurora, brilho ou vinheta; o selo vira a
   fita da etiquetadora, e só a que espera uma decisão dele vem torta.
5. **Instrumento é neutro e reto:** agulha, bordas de trecho e linha do tempo não levam estilo.
6. **Os nomes dos tokens e das classes ficam.** Troca-se o valor na raiz (`tokens.css`, `tailwind.config.ts`).

## Consequências

- Cor, letra, canto e altura mudaram na raiz, e todas as telas vieram junto. O resto do diff são os componentes
  em que a regra de uso mudou (quem leva o destaque, a fita, a agulha, a trilha).
- Os nomes `iris`, `feixe` e `pilula` deixam de descrever a aparência. É o preço de não reescrever centenas de
  classes e os testes que as citam; a IDENTIDADE §7 traz a tradução.
- O contraste passa a ser medido em três temas. O Cinza 18% é o mais apertado: meio-tom tem menos espaço entre
  o texto e o fundo, e por isso o texto dele é quase preto.
- A máquina da aurora (componente, amostra de luz da capa, "Reduzir efeitos") segue montada, com força zero.
  Retirá-la é outra demanda.

## Alternativas consideradas

- **Só trocar a paleta da Sala escura.** Descartada: a confusão estava na voz das cores, não nos tons.
- **Renomear os tokens.** Descartada agora: mudança enorme, sem efeito na tela, por cima da que muda a tela.
- **Claro bege, terminal (`//`, mono em tudo) e carimbo.** Recusados pelo dono nas rodadas 3 a 6.

## Gatilho de revisão

Um quarto tema, ou uma cor nova que não caiba em nenhuma das vozes da IDENTIDADE §2.
