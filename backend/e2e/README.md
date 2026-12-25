# Suíte de ponta a ponta

Abre o app compilado no Chromium, com o backend de verdade sobre um canal inventado. Mede
geometria e navegação, nunca imagem.

| Regra | Onde vale |
|---|---|
| A tela abre e recarrega no mesmo endereço, sem erro no console e sem rolagem dentro de rolagem | todas as telas da tabela `TELAS`; tela nova entra ali |
| O menu aberto fica inteiro ao alcance do ponteiro, fecha com Esc e devolve o foco | topo de Cortes da live, Editor e Pós |
| O voltar do app leva à tela de origem | Biblioteca → live e live → Revisão |
| O voltar do navegador leva à tela de origem | da live para Cortes, Pós, Metadados e Revisão |

## O que ficou de fora

Estes casos têm defeito conhecido. Entram no teste junto com a correção de cada um, que assim
começa vendo o teste falhar:

- o menu ⋯ das linhas de Cortes da live, da Biblioteca e de Shorts passa do fim da tela;
- o voltar do Editor, da Pós, de Metadados e do Fire não leva à origem;
- a Pós sem `?corte=` pede um corte de id vazio e recebe 404.

O menu ⋯ do Fire também não é conferido.

## Rodar

Precisa do `ffmpeg` no PATH, do `npm ci` feito em `frontend/` e em `video-renderer/` e, uma vez,
do Chromium do Playwright. De `backend/`, pelo `.venv`:

```bash
playwright install chromium
pytest e2e
```

Se o Chromium já estiver instalado e o Playwright não o achar, como nas sessões na nuvem, diga onde
ele está: `E2E_CHROMIUM=/opt/pw-browsers/chromium pytest e2e`.

Ela sobe e derruba os próprios servidores, em portas livres, com banco e build em pasta
temporária: não toca no `instance/` nem no `frontend/dist` do checkout. IA, YouTube e
Instagram ficam sem credencial. O `pytest` comum não a roda (o `testpaths` é `tests`).

Para olhar o canal inventado à mão, com o frontend que você quiser apontado para ele:

```bash
python -m e2e.servidor --porta 8297 --pasta <pasta vazia> [--sem-dados]
```

## Arquivos

| Arquivo | O que tem |
|---|---|
| `dados.py` | o canal: uma live em cada status, um corte em cada passo, shorts com e sem publicação |
| `servidor.py` | o backend isolado, semeado com esses dados |
| `sondas.py` | as medidas feitas na tela |
| `test_telas.py` | a tabela de telas e as regras |
