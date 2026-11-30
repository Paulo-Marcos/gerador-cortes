import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import type { Corte } from '@/types/models';

// D-1245 · O editor usa o mapa compacto com um corte SEMPRE aberto e esconde por CSS o
// resumo e os tempos. Quando a margem e a altura do resumo passaram para uma caixa em volta
// dele, o seletor deixou de pegá-las: o cabeçalho ganhava 40 px vazios em todo corte. A
// regra: abaixo da pista, tudo o que o mapa desenha no cabeçalho é o que o editor esconde.

vi.mock('@/features/channels/useMotivosDeExclusao', () => ({ useMotivosDeExclusao: () => ({ data: undefined }) }));

const { CabecalhoDoCorte } = await import('../CabecalhoDoCorte');

const corteDe = (id: string, numero: number) =>
  ({
    id,
    numero,
    titulo_proposto: `Corte ${id}`,
    status: 'proposto',
    inicio_seg: numero * 600,
    fim_seg: numero * 600 + 420,
    motivo_riscado: [],
  }) as unknown as Corte;

const CORTES = [corteDe('a', 1), corteDe('b', 2)];

function mapaDoCabecalho() {
  const html = renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <CabecalhoDoCorte
          projetoId="p1"
          tituloLive="Live 267"
          duracaoLiveSeg={3600}
          cortes={CORTES}
          corte={CORTES[0]}
          caminhoDoCorte={(c) => `/c/${c.id}`}
        />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return html.match(/<nav aria-label="Mapa da live"[^>]*>(.*?)<\/nav>/)![0];
}

/** As tags de abertura dos filhos diretos do primeiro elemento do trecho. */
function filhosDiretos(trecho: string): string[] {
  const filhos: string[] = [];
  let nivel = 0;
  for (const [tag, fecha] of trecho.matchAll(/<(\/?)[a-z][^>]*?\/?>/g)) {
    if (fecha) nivel -= 1;
    else {
      if (nivel === 1) filhos.push(tag);
      if (!tag.endsWith('/>')) nivel += 1;
    }
  }
  return filhos;
}

describe('D-1245 · o cabeçalho do editor não ganha o lugar do resumo', () => {
  it('abaixo da pista, só há o que o editor esconde', () => {
    const nav = mapaDoCabecalho();
    // O que a classe do `<nav>` manda esconder: [&_[data-parte=X]]:hidden.
    const escondidas = [...nav.match(/^<nav[^>]*>/)![0].matchAll(/data-parte=([a-z-]+)\]\]:hidden/g)].map((m) => m[1]);
    expect(escondidas).toEqual(['aberto', 'tempos']);

    const [, ...abaixoDaPista] = filhosDiretos(nav);
    expect(abaixoDaPista.length).toBeGreaterThan(0);
    const aVista = abaixoDaPista.filter((tag) => !escondidas.includes(tag.match(/data-parte="([a-z-]+)"/)?.[1] ?? ''));
    expect(aVista).toEqual([]);
  });
});
