import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import { ItemDoVideo } from '../ItemDoVideo';
import type { ItemDaMontagem } from '../montagensApi';

it('RN-77: o campo da pergunta diz que ela vira capítulo, e o leitor de tela também ouve', () => {
  const item: ItemDaMontagem = {
    passagem_id: 'a', inicio_seg: 60, fim_seg: 90, fala: 'fala', titulo_da_live: '', pergunta: '', papel: null,
    url_da_live: 'https://www.youtube.com/watch?v=abcdefghijk', data_da_live: '20261020',
  };
  const nada = vi.fn();
  const html = renderToStaticMarkup(
    <ItemDoVideo
      item={item} posicao={1} total={1} semVideo={false} andou={null} arrastando={false} alvo={false}
      onMudar={nada} onAndar={nada} onTirar={nada} onPegar={nada} onPassarPorCima={nada} onSoltarAqui={nada} onLargar={nada}
    />,
  );
  const campo = html.match(/<textarea[^>]*aria-describedby="([^"]+)"/);
  expect(html).toContain(`id="${campo?.[1]}"`);
  expect(html).toContain('Vira capítulo do vídeo no YouTube.');
});
