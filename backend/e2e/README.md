# Suíte de ponta a ponta

Abre o app compilado no Chromium, com o backend de verdade sobre um canal inventado. Mede
geometria e navegação, nunca imagem.

| Regra | Onde vale |
|---|---|
| A tela abre e recarrega no mesmo endereço, sem erro no console e sem rolagem dentro de rolagem | todas as telas da tabela `TELAS`; tela nova entra ali |
| O menu aberto fica inteiro ao alcance do ponteiro, fecha com Esc e devolve o foco | Biblioteca, Cortes da live (com e sem os riscados à vista), Editor, Pós, Shorts e Fire |
| O voltar do app leva à tela de origem | Biblioteca → live, live → Editor, Pós, Metadados e Revisão, e Shorts → Fire |
| O voltar do navegador leva à tela de origem | da live para Cortes, Pós, Metadados e Revisão |
| "Ver o que falhou" mostra o motivo e só oferece reiniciar | a live com erro |
| Depois do "Reiniciar", a tela segue a live até o fim sem recarregar | a live com erro, com as leituras dela simuladas |
| "Publicar 1 corte" abre o lote sem sair da tela, e um clique não envia nada | Revisão |
| O lote do YouTube diz o canal de destino e mostra a capa que será enviada, ou "Sem capa" | Cortes da live, Metadados e Revisão |
| Canal trocado com o lote aberto não envia; com 30 cortes, o canal e os botões seguem à vista | Revisão, nos três temas e em 700 px |
| O endereço que não existe diz isso e dá a saída | a live e as etapas dela; o Fire e a prateleira |
| Com a API fora do ar, a tela não afirma "0 cortes" | Cortes da live |
| A Pós sem `?corte=` escolhe um corte sem pedir o de id vazio | Pós |
| A página Temas mostra as passagens guardadas e filtra por tema | Temas |
| As sete etapas da trilha cabem na linha | telas de dentro da live, a 1366 e 1920; Cortes da live e Pós também de 1600 a 1919 |
| O intervalo que cada IA sugeriu cabe na coluna do corte, sem passar por cima da duração | Cortes da live, em 1024, 1200, 1252, 1280 e 1440 |
| O atalho "Shorts deste corte" cabe na coluna do corte, dos dois lados do limiar das etapas | Cortes da live, em 1024, 1200, 1279, 1280, 1366 e 1440 |
| O cartão da live sem cortes abre a tela que tem o botão "Analisar com a IA" | Biblioteca → live, a 1366 e 1920 |
| A dica da busca, os pesos do ranking e o tamanho do vídeo aparecem à vista | Biblioteca, Ranking e Revisão |
| O roteiro do vídeo se ordena arrastando e pelo teclado, e reabre igual | Montar vídeo |
| "Gerar vídeo" acompanha a montagem até o fim sem recarregar, e o vídeo montado não oferece analisar nem baixar | Montar vídeo → Cortes da live, com a montagem simulada |
| O vídeo montado não oferece guardar passagem, e lembra que o crédito é à mão | Editor e Metadados |
| Salvar e aplicar preset no modal de posição esperam o palco ser lido; se a leitura falha, o modal avisa e deixa tentar de novo | Pós, com a leitura do palco presa ou falhando |
| O atalho "Definir ▾ → preset" espera o palco do nível para o preset entrar inteiro, avisa e deixa tentar de novo na falha (também pelo teclado), e o preset antigo não espera | Pós, com a leitura do palco presa ou falhando |
| O corte sem palco próprio herda o da live, senão o do canal, e nada do herdado é gravado nele | Fire |
| A frase da sincronia do short, a prévia já no tempo da voz (no bruto e no palco) e o ajuste à mão, que fica depois de recarregar | Fire, com a medida da live simulada |
| Os cartões da coluna do Fire já abrem no lugar final: o "ajustar" não anda depois de aparecer | Fire, com os padrões da live e do canal demorando |
| O motivo da nota do bruto toca na Pós no ponto certo do bruto, numa faixa que não cobre o vídeo, e leva à tela de corte e ao próximo; fechada a faixa, volta o vídeo final | Pós e Editor, com a nota simulada |
| Todo bruto diz o que o app concluiu da sincronia, inclusive o antigo, e a correção já vista não some; o bruto que se mede sozinho mostra o resultado sem clique | Pós, com o parecer do bruto antigo de verdade e os outros simulados |
| "Montar resumo" pede, acompanha e leva ao roteiro sem recarregar, e a faixa aparece uma vez só | Cortes da live → Montar vídeo, com o resumo simulado |
| A lista de assuntos da live abre no assunto do momento, e o clique leva o player até ele | Editor, com o mapa simulado |

## Rodar

Precisa do `ffmpeg` no PATH, do `npm ci` feito em `frontend/` e em `video-renderer/` e, uma vez,
do Chromium do Playwright. De `backend/`, pelo `.venv`:

```bash
playwright install chromium
pytest e2e
```

Se o Chromium já estiver instalado e o Playwright não o achar, como nas sessões na nuvem, diga onde
ele está: `E2E_CHROMIUM=/opt/pw-browsers/chromium pytest e2e`.

Uma execução por vez em cada checkout: o Vite recusa dois builds da mesma pasta.

Ela sobe e derruba os próprios servidores, em portas livres, com banco e build em pasta
temporária: não toca no `instance/` nem no `frontend/dist` do checkout. IA, YouTube e
Instagram ficam sem credencial. O `pytest` comum não a roda (o `testpaths` é `tests`);
no CI, quem roda é o job "Ponta a ponta", em todo PR,
em duas partes ao mesmo tempo: `test_telas.py` numa, todos os outros arquivos na outra.

Para olhar o canal inventado à mão, com o frontend que você quiser apontado para ele:

```bash
python -m e2e.servidor --porta 8297 --pasta <pasta vazia> [--sem-dados]
```

## Mudar a suíte

Os `.py` daqui são travados (`testes-sao-contrato`): mudar um caso, um dado ou uma sonda, e até
acrescentar uma tela a `TELAS`, pede autorização do dono. Caso novo em arquivo novo é livre.

## Arquivos

| Arquivo | O que tem |
|---|---|
| `dados.py` | o canal: uma live em cada status, um corte em cada passo, shorts com e sem publicação, um tema com vídeo em montagem |
| `servidor.py` | o backend isolado, semeado com esses dados |
| `sondas.py` | as medidas feitas na tela |
| `rede.py` | a espera da tela assentar, que não conta o vídeo ainda baixando |
| `test_telas.py` | a tabela de telas e as regras |
| `test_lista_de_cortes.py` | a largura da linha do corte |
| `test_assuntos_da_live.py` | o mapa de assuntos no editor |
| `test_gerar_video.py` | do roteiro ao vídeo montado |
