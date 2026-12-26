import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import { AvisoDasRegioes } from '../AvisoDasRegioes';

// RN-72: a dúvida sobre a origem das regiões atravessa as trocas do bruto, e não pode
// esconder a região que saiu na última.
it('diz a dúvida e o que saiu', () => {
  const html = renderToStaticMarkup(<AvisoDasRegioes aviso={{ sumiram: 1, encolheram: 0, sem_registro: true }} />);
  expect(html).toContain('Confira as regiões de layout.');
  expect(html).toContain('1 região de layout saiu do vídeo');
});
