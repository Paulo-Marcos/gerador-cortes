"""A partir de quanto se corrige sozinho a webcam atrasada (RN-56 no bruto, RN-88 no short).

O bruto e o short decidem com os mesmos números: se divergissem, o short "acertaria" por cima
do que o bruto escolheu não mexer.

- **Atraso só num pedaço da live** (degrau): é a diferença contra o trecho bom da mesma
  pessoa, e o viés do método se cancela. Vale o valor cheio.
- **Live atrasada do começo ao fim:** não há trecho bom, e a medida leva junto o viés do
  rosto, de até 133 ms nos que se mediu. Com 300 ms medidos, o atraso real é de 167 ou mais,
  e o que sobra depois de corrigir é sempre menor que ele: nada piora. Abaixo disso não se
  mexe.
"""

LIVE_INTEIRA_MINIMO_MS = 300
# Um degrau que desfaz quase todo o atraso da live deixa uma sobra que não se percebe.
SOBRA_MINIMA_MS = 100


def obter_atraso_firme(live_inteira_ms: int) -> int:
    """O atraso da live de ponta a ponta, quando é grande o bastante para corrigir; senão 0."""
    return live_inteira_ms if abs(live_inteira_ms) >= LIVE_INTEIRA_MINIMO_MS else 0
