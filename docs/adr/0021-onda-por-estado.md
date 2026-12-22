# ADR-0021: A onda do Bruto tem uma cor por estado

- **Status:** Aceito
- **Data:** 2026-12-22 (decisão do dono em 2026-12-22, vendo o antes e o depois nos três temas)
- **Decisores:** Paulo Marcos
- **Relacionado:** issue 565, [ADR-0020](0020-vozes-distintas.md) (o mesmo critério de distância, agora na onda),
  [docs/design/IDENTIDADE.md](../design/IDENTIDADE.md) §2 e §6

## Contexto

A onda tinha uma cor só, e o trecho era pintado por cima dela: o tom da categoria e o véu. Dentro de um trecho
que sai, a onda ficava a 1,7:1 do próprio fundo. Trocar a cor não resolvia: com a pintura por cima, nem preto
nem branco passavam de 2,9:1.

## Decisão

1. **O véu e o tom da categoria são o fundo do trecho**, e a onda passa na frente. O véu continua liso (D-1272).
2. **A onda ganha uma cor por estado:** fica (`onda`, que só muda no Cinza 18%), sai pela IA (`onda-sai`), sai ajustado por
   você (`onda-voce`) e fora do corte (`onda-fora`). O já tocado é a mesma cor a 60%.
3. **São tokens próprios, só da onda.** As vozes (`aviso`, `info`, `ok`, `erro`, `fire`) não mudam de valor.
4. **O trecho dentro de outro** não tem cor própria, porque conta uma vez só: leva um contorno na frente da onda.
5. **O que fica é o que chama mais:** o contraste da onda que fica com o fundo dela é maior ou igual ao da que sai,
   em qualquer trecho, e o que sai fica no tom mais discreto que ainda se lê a 3:1.
6. **A legenda pinta com os mesmos tokens** e passa a nomear o "fora do corte".

## Consequências

- Os quatro estados ficam em 3:1 ou mais sobre todo fundo em que aparecem, nos três temas.
- A cor não é a única pista: o véu, a borda e o friso do trecho continuam dizendo o estado.
- **No Cinza 18% a onda é toda escura:** fica quase preto, sai pela IA grafite, sai por você marrom. Foi a escolha
  do dono entre duas opções medidas. O preço é "pela IA" e "por você" ficarem perto (0,071 em OKLab, contra 0,117
  ou mais nos outros temas), e, na parte já tocada, os três se igualarem na onda. Ali quem separa os
  estados é o véu, a borda e o friso.
- O já tocado fica abaixo de 3:1, de propósito: ele recua para a agulha e o que falta ouvir aparecerem.

## Alternativas consideradas

- **Só trocar a cor da onda.** Descartada: o teto era 2,9:1.
- **Enfraquecer o véu.** Descartada: ele deixaria de dizer "sai", e a onda seguiria sem distinguir quem decidiu.
- **No Cinza 18%, a onda clara (sai branco, por você amarelo).** Descartada pelo dono: separa melhor os estados, mas o que
  sai salta mais aos olhos do que o que fica.
- **Usar o destaque no trecho ajustado.** Descartada: o destaque espera uma decisão, e essa já foi tomada.

## Gatilho de revisão

Um estado novo na linha do tempo, uma categoria de trecho com cor nova, ou um tema novo.
