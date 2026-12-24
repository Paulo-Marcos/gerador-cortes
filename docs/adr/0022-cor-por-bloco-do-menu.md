# ADR-0022: O menu lateral tem uma cor por bloco

- **Status:** Proposto (o pedido é do dono; vira Aceito com o ok dele no merge, vendo o antes e o depois)
- **Data:** 2026-12-24
- **Decisores:** Paulo Marcos
- **Relacionado:** [ADR-0019](0019-identidade-em-tres-temas.md) (complementado, não substituído),
  [ADR-0020](0020-vozes-distintas.md) (o critério de distância), [docs/design/IDENTIDADE.md](../design/IDENTIDADE.md) §2 e §6

## Contexto

O ADR-0019 deixou o menu lateral todo neutro: cor, só em quem tem voz. No uso, o dono achou o menu apagado e
pediu azul, roxo e verde, sem perder a leitura do item ativo. As três cores já têm dono: na Ardósia e na Névoa,
roxo é o destaque; azul é o trabalho do app; verde é pronto.

## Decisão

1. **A cor diz o bloco do menu, não um estado:** Produção azul, Inteligência roxo, Ferramentas verde. A Fila de
   render fica de fora: o disco dela é estado (`info`), e sobre um ladrilho azul um azul passaria pelo outro. O
   ladrilho dela é neutro (`vidro-3`).
2. **São tokens próprios** (`area-producao`, `area-inteligencia`, `area-ferramentas`), só do trilho. As vozes não
   mudam de valor.
3. **A cor mora só no ladrilho do ícone:** o glifo cheio sobre 20% da mesma cor. Título de bloco e rótulo ficam
   neutros.
4. **O item atual não leva a cor do bloco:** continua no neutro cheio (`iris`). Entre ladrilhos tingidos, ele é o
   único sólido, e se separa por luz, não por matiz.

## Consequências

- O destaque continua sendo o único roxo em fundo cheio, contorno ou texto. No menu, o
  roxo é um ícone sobre um ladrilho de 28 px (32 recolhido), tingido a 20%.
- O roxo do bloco e o do destaque são parentes: 0,064 em OKLab na Ardósia, e
  0,042 em deuteranopia. O que os separa de fato é a forma e o
  lugar.
- O ícone perde contraste em relação ao cinza de antes (de 5,8:1 ou mais para 3,3:1 ou mais). Fica acima dos 3:1
  que o WCAG AA pede de um ícone; o rótulo ao lado não mudou.
- Azul e roxo se fundem na deuteranopia e na protanopia. Nada se perde: a cor repete o título, a ordem e o rótulo.

## Alternativas consideradas

- **Usar as vozes (`info`, `aviso`, `ok`).** Descartada: o menu diria "trabalhando", "espera por você" e "pronto"
  o tempo todo, e o destaque deixaria de apontar.
- **Uma cor por item.** Descartada: onze cores não dizem nada, e nenhuma ficaria longe das vozes.
- **Pintar o item atual com a cor do bloco.** Descartada: ele disputaria com os vizinhos da mesma cor, e o neutro
  é a voz de "onde você está".

## Gatilho de revisão

Um quarto bloco no menu, ou o roxo do menu ser confundido com uma decisão pendente no uso.
