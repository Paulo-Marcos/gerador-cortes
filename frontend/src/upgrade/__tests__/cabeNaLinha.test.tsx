import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { BotaoDeBusca } from '../PontaDaBarra';
import { TrilhaDeEtapas } from '../TrilhaDeEtapas';
import { trilhaDaLive } from '../trilhaDaLive';

// A geometria é medida em `backend/e2e` (aqui não há navegador). Isto fixa quem cede o espaço.

const casas = () => {
  const etapas = trilhaDaLive('pos', 'p1', 'c1', {
    statusDoProjeto: 'analisado',
    arquivosLimpos: false,
    cortes: [{ id: 'c1', status: 'aprovado' }],
    exportados: [],
  });
  const html = renderToStaticMarkup(
    <MemoryRouter>
      <TrilhaDeEtapas etapas={etapas} />
    </MemoryRouter>,
  );
  return [...html.matchAll(/<a [^>]*>.*?<\/a>/g)].map((m) => m[0]);
};
const classeDoLink = (casa: string) => /<a [^>]*class="([^"]*)"/.exec(casa)![1].split(' ');

describe('a trilha da live sem espaço', () => {
  it('encolhe só a etapa atual, cortando o texto dela com reticências', () => {
    const [atual, ...outras] = casas().sort((a) => (a.includes('aria-current') ? -1 : 1));
    expect(outras).toHaveLength(6);
    expect(classeDoLink(atual)).not.toContain('flex-none');
    expect(atual).toMatch(/<small class="[^"]*\bmin-w-0\b[^"]*\btruncate\b/);
    for (const casa of outras) expect(classeDoLink(casa)).toContain('flex-none');
  });
});

describe('a busca do cabeçalho', () => {
  it('tem a largura da própria dica, sem reticências no meio', () => {
    const html = renderToStaticMarkup(<BotaoDeBusca larga />);
    expect(html).toContain('Buscar live, tela ou ação…');
    expect(html).not.toMatch(/\btruncate\b|\bw-\[/);
  });
});
