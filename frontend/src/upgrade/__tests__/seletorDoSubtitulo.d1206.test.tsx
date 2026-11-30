// D-1206: a regra "subtítulo espremido sai da linha do topo" (D-1196) tem duas pontas, a
// marca no HTML da `LinhaDoTopo` e a medida em `apertoDaBarra`. Nenhum teste ligava as
// duas: apagar uma delas deixava a suíte verde, e o "10…" voltava à tela.
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { LinhaDoTopo } from '../LinhaDoTopo';
import { ATRIBUTO_DO_SUBTITULO, medirBarra, proximoAperto, SELETOR_DO_SUBTITULO, SEM_APERTO } from '../apertoDaBarra';

vi.mock('@/upgrade/apertoDaBarra', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/upgrade/apertoDaBarra')>();
  return {
    ...real,
    useApertoDaBarra: () => ({ barra: { current: null }, trilha: { current: null }, espacador: { current: null }, nivel: 0 }),
  };
});

const SUB = 'subtitulo-sob-medida';

/** Uma barra com a trilha larga: só o subtítulo cortado pode pedir aperto. */
function pecas(subtitulo: { clientWidth: number; scrollWidth: number }) {
  return {
    barra: { clientWidth: 1300, scrollWidth: 1300 },
    trilha: { offsetWidth: 760, querySelector: (seletor: string) => (seletor === SELETOR_DO_SUBTITULO ? subtitulo : null) },
    espacador: { offsetWidth: 8 },
  };
}

describe('D-1206 · a ligação da regra do subtítulo espremido', () => {
  it('a linha do topo marca o subtítulo com o atributo que a medida procura', () => {
    const html = renderToStaticMarkup(
      <MemoryRouter>
        <LinhaDoTopo trilha={[{ texto: 'Biblioteca', to: '/projetos' }, { texto: 'Metadados' }]} cabecalho={{ sub: SUB }} />
      </MemoryRouter>,
    );
    expect(ATRIBUTO_DO_SUBTITULO).toBe('data-subtitulo');
    expect(SELETOR_DO_SUBTITULO).toBe(`[${ATRIBUTO_DO_SUBTITULO}]`);
    const marcados = [...html.matchAll(new RegExp(`<span[^>]*\\s${ATRIBUTO_DO_SUBTITULO}="[^"]*"[^>]*>([^<]*)<`, 'g'))];
    expect(marcados.map((m) => m[1])).toEqual([SUB]);
  });

  it('a barra mede o subtítulo cortado e cede o degrau 1', () => {
    const medida = medirBarra(pecas({ clientWidth: 34, scrollWidth: 300 }));
    expect(medida).toEqual({ largura: 1300, folga: 0, trilha: 760, transbordo: 0, subtituloEspremido: true });
    expect(proximoAperto(SEM_APERTO, medida)).toEqual({ nivel: 1, cedeuEm: [1300] });
  });

  it('subtítulo inteiro não aperta a barra', () => {
    const medida = medirBarra(pecas({ clientWidth: 300, scrollWidth: 300 }));
    expect(medida.subtituloEspremido).toBe(false);
    expect(proximoAperto(SEM_APERTO, medida)).toEqual(SEM_APERTO);
  });
});
