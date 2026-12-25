import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));

import { AtalhosPage } from '../AtalhosPage';

// A tela escrevia "ARROWLEFT" na tecla e anunciava comandos da casca antiga.
describe('a tela de Atalhos', () => {
  const html = renderToStaticMarkup(
    <MemoryRouter initialEntries={['/atalhos']}>
      <AtalhosPage />
    </MemoryRouter>,
  );

  it('desenha as setas no lugar do nome da tecla', () => {
    expect(html).toMatch(/<kbd[^>]*>←<\/kbd>/);
    expect(html).toMatch(/<kbd[^>]*>→<\/kbd>/);
    expect(html).not.toMatch(/arrow(?:left|right)<\/kbd>/i);
  });

  it('não lista mais painéis, abas e fila da casca antiga', () => {
    expect(html).not.toMatch(/Colapsar\/expandir|[Aa]ba de trabalho/);
  });
});
