# A identidade do CutCut

A bancada de quem corta: papel e ferramenta, não vidro e luz. O fundo é quieto, o instrumento é preciso, e
a cor só aparece quando alguma coisa espera por você. Decisão: [ADR-0019](../adr/0019-identidade-em-tres-temas.md); a força das cores,
[ADR-0020](../adr/0020-vozes-distintas.md); as cores da onda, [ADR-0021](../adr/0021-onda-por-estado.md); as cores do menu,
[ADR-0022](../adr/0022-cor-por-bloco-do-menu.md).

## 1. Três temas

| Tema | `data-theme` | Para quê |
|---|---|---|
| **Ardósia** | `dark` (padrão) | o escuro que não é preto: cinza-azulado, com o texto um pouco abaixo do branco |
| **Névoa** | `light` | o claro que não é branco nem bege: cinza-frio, painéis um degrau acima do fundo |
| **Cinza 18%** | `cinza` | o meio-tom da mesa de cor: o olho julga a imagem contra um neutro, sem o fundo puxar |

O **Auto** segue o sistema e alterna entre Ardósia e Névoa: o sistema não tem meio-tom para pedir. Os três
declaram o mesmo conjunto de tokens, em `frontend/src/styles/tokens.css`.

## 2. Cada cor tem uma voz

| Voz | Token | Quem usa |
|---|---|---|
| **Destaque**: espera por você | `aviso` (texto), `feixe` + `sobre-feixe` (fundo), `feixe-fio` (contorno) | o botão primário, a fita `convite`, a etapa atual da trilha, a ação e a etapa da linha que pedem decisão sua, a frase "4 cortes esperam o seu ok", o aviso a conferir |
| **Trabalho do app** | `info`, `info-suave` | baixando, analisando, renderizando, gerando cenas, a barra de progresso |
| **Neutro de marca** | `iris` | onde você está (trilho, aba, corte aberto no mapa), o que está marcado, o link comum |
| **Pronto** | `ok` | no ar, aprovado, salvo |
| **Falha** | `erro` | erro e a ação de riscar ou excluir |
| **Fire** | `fire` | só o ícone do Fire |
| **Onda** | `onda` (fica), `onda-sai` (sai, pela IA), `onda-voce` (sai, ajustado por você), `onda-fora` (fora do corte) | só a forma de onda e a legenda dela |

**A cor do menu não é voz, é endereço** ([ADR-0022](../adr/0022-cor-por-bloco-do-menu.md)). No trilho, o ladrilho
do ícone leva a cor do bloco: Produção em azul (`area-producao`), Inteligência em roxo (`area-inteligencia`),
Ferramentas em verde (`area-ferramentas`). Vale só ali: nunca em texto, botão, fita ou fora do trilho. A Fila
de render não leva cor de bloco: o disco dela é estado (`info`), sobre um ladrilho neutro. O item
atual troca essa cor pelo neutro cheio (`iris`), e por isso é o único ladrilho sólido da coluna.

O destaque é roxo na Ardósia e na Névoa, e dourado no Cinza 18%, onde o roxo some no meio-tom.

**O teste de decisão:** falta uma decisão da pessoa, que ninguém toma por ela? É destaque. São três no caminho
do corte: dar o ok, validar as cenas e publicar. O app está trabalhando? É azul. É andamento (gerar bruto,
renderizar, completar metadados), lugar ou notícia? É neutro. Andamento também pede um clique, mas o clique
não decide nada: se ele acendesse, toda linha da lista acenderia, e o destaque deixaria de apontar.

Na lista de cortes quem acende é a ação da linha; a fita "Proposto" fica neutra, senão uma live recém-analisada
abriria com todas as fitas tortas.

**As exceções**, em que a cor do destaque aparece sem pedir decisão:

- no editor, o contorno do trecho sob a agulha e a faixa de aviso da onda, que precisam se soltar do véu neutro;
- na avaliação: a nota baixa do corte (menos de 20), as estrelas, e o degrau médio do veredito e da gravidade
  do bruto;
- no sinal de que falta ou se perdeu alguma coisa: texto que falta e capa pendente antes de publicar, Fire sem
  bruto, trabalho perdido na fila, dado desatualizado;
- na cor de um tipo de cena, que é só para distinguir um tipo do outro.

## 3. A letra

**Barlow** na tela (400 a 800) e **Roboto Mono** no que se mede: timecode, duração, contagem e a fita. O título
de tela é 28/34 em 600, e a palavra acesa pesa 700, sem trocar de cor. Corpo 14/20. Piso de 11 px.

## 4. A forma

Cantos de 4 (etiqueta), 5 (ladrilho), 6 (botão e campo), 8 (cartão) e 10 (diálogo). Redondo, só o que é redondo: avatar,
anel da nota, interruptor. Uma borda de 1 px separa as superfícies; sombra, só no que flutua. Nada brilha.

- **O botão primário** é cheio no destaque, com contorno de 1,5 px. Um por tela.
- **A fita** (`Selo`) é a etiquetadora: pontas cortadas, mono, maiúscula. Só a que espera por você vem torta
  (2,5 graus). É a única maiúscula da tela.
- **A etapa** é um quadrado de 9 px: cheio, atual ou vazado.

## 5. Precisão antes de estilo

O que serve para mirar não leva enfeite: a agulha é um traço reto em `foco`, com o tempo numa etiqueta da
mesma tinta; as bordas dos trechos são retas; a fita torta nunca entra na linha do tempo. A capa e o vídeo
aparecem como são, sem vinheta nem filtro.

## 6. Contraste

Texto e vozes em 4,5:1 ou mais sobre toda superfície, nos três temas; voz sobre o próprio tingido de 13%, também,
no fundo, no painel, no poço e no que flutua. Sobre o fundo de escolhido (`iris-suave`), o texto secundário sobe
de `fg-3` para `fg-2`; o `index.css` faz a troca sozinho. Borda de campo e onda em 3:1 ou mais. Quem mede são o
`identidade.d1289.test.ts`, o `identidadePintada.d1289.test.ts` e o `textoLegivelNoEscolhido.d1294.test.tsx`,
lendo o `tokens.css` e o `index.css`: cor nova que não passe reprova.

**Distância entre as vozes** ([ADR-0020](../adr/0020-vozes-distintas.md)). Contraste com o fundo não basta: dois
pastéis de mesma luz se leem bem e se confundem entre si. A distância em OKLab entre dois estados (`aviso`,
`info`, `ok`, `erro`) é de pelo menos 0,11 na Ardósia, 0,15 na Névoa e 0,09 no Cinza 18%, e nenhum par se funde
nos três daltonismos comuns. Mesmo assim, a cor nunca é a única pista: a fita leva uma forma por tom, e o estado
vem escrito. Quem mede é o `vozesDistintas.test.ts`, com o piso de cada tema.

**O menu** ([ADR-0022](../adr/0022-cor-por-bloco-do-menu.md)). O ícone tem 3:1 ou mais sobre o próprio ladrilho (a
cor do bloco a 20%), em repouso e sob o ponteiro, e o ladrilho do item atual tem 3:1 ou mais sobre o de qualquer
bloco. Azul e roxo se fundem para quem tem daltonismo; por isso a cor só repete o que o título, a ordem e o
rótulo já dizem. Quem mede é o `areasDoTrilho.test.tsx`.

**A onda** ([ADR-0021](../adr/0021-onda-por-estado.md)). O véu e o tom da categoria ficam atrás dela, e cada estado
tem 3:1 ou mais sobre todo fundo em que aparece. O que fica nunca tem menos contraste que o que sai. O pedaço já tocado é a mesma cor a 60%, e só ele fica abaixo
disso. Quem mede é o `ondaPorEstado.test.ts`.

## 7. Os nomes antigos

`iris`, `feixe`, `sobre-feixe`, `pilula`, `aurora` e `halo` vieram da Sala escura e ficaram: são o contrato de
centenas de classes e testes. O valor mudou, o nome não. `feixe` é cor cheia (as três paradas são iguais), e a
aurora está com força zero: não aparece em nenhum tema.
