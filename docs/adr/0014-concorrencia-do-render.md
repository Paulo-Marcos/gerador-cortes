# ADR-0014: Controle de concorrência do render

- **Status:** Aceito (retroativo)
- **Data:** 2026-09-22
- **Decisores:** Paulo Marcos
- **Emenda:** [ADR-0002](0002-ipc-fila-de-arquivos-backend-worker.md) (a fila de arquivos continua valendo)

## Contexto

A fila de arquivos (ADR-0002) entrega os jobs ao worker, mas não diz **quantos
pipelines** podem rodar juntos. Sem limite, cada clique em "renderizar" abria um
pipeline novo disputando o mesmo worker: na PROD, a razão tempo-de-render por
tempo-de-clip foi de 1,16x (um de cada vez) para 4,68x (vários ao mesmo tempo).

## Decisão

O render passa por um **portão global** (`services/render/remotion_render.py`):

- **D-440:** um semáforo único para o pipeline inteiro. Ele nasce "preguiçoso", dentro
  do event loop do servidor.
- **D-441:** o portão tem **dois lugares**, com contrapressão de memória: o segundo
  render só entra se houver pelo menos `RENDER_MIN_RAM_LIVRE_MB` livres, porque a
  etapa de grade já trabalha perto do limite de memória. O primeiro render nunca
  espera. Se não der para ler a RAM, o segundo não é vetado.
- O worker (`native_worker.js`) mantém os limites dele por categoria de job. A
  concorrência de frames do Remotion vem no `--concurrency` que o backend manda em
  cada render; `REMOTION_CONCURRENCY` (padrão 12, validado) só vale para o comando
  que chega sem ele.

- **D-843:** o render do **short** passa pelo mesmo portão (`vaga_de_render`). Corte e
  short dividem as mesmas vagas, porque a máquina é uma só. Antes, cada clique de short
  abria um render sem limite, e o recorte morria no timeout esperando atrás dos outros.
- **D-843:** o `timeout_sec` de um job mede só a **execução** (a partir do `ack_`). A
  espera na fila do worker tem teto próprio, `RENDER_ESPERA_NA_FILA_MAX_SEG` (padrão
  4 h), porque um passo curto do short pode esperar atrás de uma grade de horas.
- **D-843:** a camada do short tenta de novo como o overlay do corte
  (`overlay_max_attempts`): o Chrome do Remotion que não sobe em 25 s é transiente.
- **D-844:** quem divide a vaga aparece na fila global. O render do short é o job
  `short:<id>` (na espera ou rodando, com o passo), e cancelá-lo para a task e os jobs
  do worker, como o render do corte.
- **Trilhas do bruto:** o bruto não ocupa vaga no portão, porque o job dele já é
  exclusivo no worker (categoria `default`). O paralelismo dele fica **dentro** desse job:
  `BRUTO_TRECHOS_EM_PARALELO` trechos cortados ao mesmo tempo (padrão 3), e em série
  quando a RAM livre está abaixo do mesmo `RENDER_MIN_RAM_LIVRE_MB`. Soltar brutos de
  cortes diferentes ao mesmo tempo daria o mesmo ganho somando por fora do portão.

## Consequências

- Dois renders no máximo, e o segundo só com folga de memória: a máquina não trava
  por excesso de paralelismo.
- Renders a mais **esperam** no portão, em vez de falhar. A tela do short diz o motivo
  da espera (vaga ou RAM).
- Com o worker parado, um job só desiste quando passa o teto da espera na fila, e não
  mais no timeout do passo.

## Alternativas consideradas

- **Sem limite:** foi o estado anterior, e a medição acima mostra o custo.
- **Um de cada vez, sempre:** desperdiça a máquina quando há memória de sobra.

## Gatilho de revisão

Uma máquina com recursos muito diferentes (onde dois lugares seja pouco ou muito),
ou render remoto.
