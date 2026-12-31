import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { EstiloNoModal } from '../EstiloNoModal';

// Sem a origem lida, a faixa do estilo dizia "carregando…" também quando a leitura falhou, ao lado do
// aviso "Não consegui ler o palco.".

const faixa = (props: { origem?: 'projeto'; ilegivel?: boolean }) =>
  renderToStaticMarkup(<EstiloNoModal alvo="corte" estilo="atual" origem={props.origem} onEstilo={() => undefined} {...props} />);

it('enquanto a leitura está a caminho, diz que está carregando', () => {
  expect(faixa({})).toContain('carregando…');
});

it('quando a leitura falhou, diz que não foi lido, e não que está carregando', () => {
  expect(faixa({ ilegivel: true })).not.toContain('carregando');
  expect(faixa({ ilegivel: true })).toContain('palco não lido');
});

it('com a origem lida, diz de onde o estilo vem', () => {
  expect(faixa({ origem: 'projeto' })).toContain('ajustado para este projeto');
});
