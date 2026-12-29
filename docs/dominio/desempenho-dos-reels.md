# Desempenho dos Reels (RN-87)

O app lê, uma vez por dia, quantas views cada Reel da conta do canal tem. Serve para, com
dados do próprio canal, saber em que horários os Reels vão melhor.

## Por que uma leitura por dia

No YouTube dá para perguntar hoje "quantas views este vídeo teve nos primeiros 28 dias". O
Instagram só responde "quantas tem agora". Um Reel das 12h com 30 dias e 900 views não é
melhor que um das 18h com 3 dias e 600: ele só teve mais tempo. Para comparar os dois na mesma
idade, o app precisa ter anotado o total quando cada um tinha 7 dias.

Como o app não abre todo dia, o valor sai das duas leituras em volta do 7º dia. Exemplo: 1.000
views aos 6,5 dias e 1.400 aos 8,5 dão 1.100 aos 7. Se as duas estiverem a mais de 3 dias uma da
outra, o Reel fica **sem medida** e fora da conta.

## O que não dá

- **Reel que já tinha mais de 7 dias na primeira leitura:** nunca terá medida, porque o
  Instagram não conta o passado.
- **Reel antigo ou enviado pelo robô:** entra na conta de horários, mas só se liga ao short se
  o link gravado no app for o mesmo. Por data ou legenda, o app não arrisca.
- **Quando os seguidores estão online:** ficou de fora. Não confirmamos que o Instagram entrega
  esse dado para o tipo de login que o app usa.
- **Uso na sugestão de horários:** a medida é guardada desde já; a ligação com a conta de
  horários do canal vem depois.

## Conferir no PC (uns 10 minutos)

Nada disto foi testado contra o Instagram de verdade: os testes usam um dublê. Os nomes das
telas da Meta podem variar.

1. Espere uns 2 minutos com o app aberto e entre em Configurações › Aplicação › Conta de cada
   destino. Abaixo de **Instagram (API)**, sem a permissão, aparece "Falta ao token do Instagram a permissão…".
2. Clique em **Como autorizar** e siga os passos. O token vai do painel da Meta direto para o
   `backend/.env`; não o cole em conversa, issue ou PR.
3. Abra o app e clique em **Ler os Reels agora**. O esperado é "Reels acompanhados: …" e a hora da
   última leitura.
4. Publique um Reel como sempre. Ele tem de sair igual, com ou sem a permissão.
5. No dia seguinte, a hora da última leitura tem de ter mudado sozinha.

Se aparecer "o Instagram recusou a leitura (erro N)", o número N é o que ajuda a achar a causa.
