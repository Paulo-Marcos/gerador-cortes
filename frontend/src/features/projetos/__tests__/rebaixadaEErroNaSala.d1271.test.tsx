import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import type { Projeto } from '@/types/models';
import BibliotecaPage from '../BibliotecaPage';
import { comFirePendente, diasDaRegua, esperandoVoce, estadoDaCasa, prontasParaLimpar } from '../regrasDaBiblioteca';
import { projeto } from './fixtures/projetoDaSala';

// D-1271 (P4 e P5 do Paulo): a live limpa que ele mandou baixar de novo volta à sala já no
// pedido, e a que falhou aparece mesmo antiga.

const h = vi.hoisted(() => ({ projetos: [] as unknown[] }));

vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: () => undefined,
}));
vi.mock('../useProjetos', async (original) => ({
  ...(await original<typeof import('../useProjetos')>()),
  useProjetos: () => ({ data: h.projetos, isLoading: false, isError: false, error: null, refetch: vi.fn() }),
}));

function abrir(projetos: Projeto[]) {
  h.projetos = projetos;
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter>
          <BibliotecaPage />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

/** O HTML de UMA seção: o título da live aparece também na régua e no "Continue". */
const secao = (html: string, titulo: string) =>
  html.match(new RegExp(`<section aria-label="${titulo}".*?</section>`, 's'))?.[0] ?? '';
const cartoes = (html: string) => [...html.matchAll(/role="article" aria-label="([^"]*)"/g)].map((m) => m[1]);

const ids = (lives: Projeto[]) => lives.map((p) => p.id);
const limpa = { arquivos_limpos: true, total_cortes: 3, total_aprovados: 2 };
const noAr = { total_cortes: 2, total_aprovados: 2, total_publicados: 2 };

describe('a live limpa que está sendo baixada de novo (P4 do Paulo)', () => {
  const rebaixando = projeto({ id: 'volta', titulo_live: 'Volta', data_live: '20250101', ...limpa, rebaixando_video: true });
  const outras = Array.from({ length: 9 }, (_, i) =>
    projeto({ id: `o${i}`, titulo_live: `Outra ${i}`, criado_em: '2026-11-30T10:00:00', total_cortes: 3, total_aprovados: 1 }),
  );

  it('já está na sala no pedido de baixar, em "Esperando você", sem tomar a vaga das começadas', () => {
    const naColuna = cartoes(secao(abrir([...outras, rebaixando]), 'Esperando você'));
    expect(naColuna[0]).toBe('Volta');
    expect(naColuna).toHaveLength(5);
  });

  it('publicada inteira ou com Fire, também; e em uma coluna só', () => {
    const publicada = projeto({ id: 'pub', ...noAr, arquivos_limpos: true, rebaixando_video: true });
    const comFire = { ...rebaixando, id: 'fire', fires_pendentes: 1 };
    expect(ids(esperandoVoce([publicada, comFire], undefined)).sort()).toEqual(['fire', 'pub']);
    expect(comFirePendente([publicada, comFire], undefined)).toEqual([]);
    expect(prontasParaLimpar([publicada])).toEqual([]);
  });

  it('conta na frase da casa; sem o pedido, segue fora da sala', () => {
    expect(estadoDaCasa([rebaixando])).toBe('1 live espera você.');
    expect(abrir([...outras, { ...rebaixando, rebaixando_video: false }])).not.toContain('Volta');
  });
});

describe('a live com erro (P5 do Paulo)', () => {
  const erro = projeto({ id: 'erro', titulo_live: 'Falhou', data_live: '20250101', criado_em: '2025-01-01T10:00:00', status: 'erro' });
  const outras = Array.from({ length: 9 }, (_, i) =>
    projeto({ id: `o${i}`, criado_em: '2026-11-30T10:00:00', total_cortes: 3, total_aprovados: 1 }),
  );

  it('antiga e sem corte aprovado, entra em "Esperando você" e diz o que fazer', () => {
    expect(diasDaRegua([...outras, erro], new Date()).flatMap((d) => d.lives.map((l) => l.id))).not.toContain('erro');
    const coluna = secao(abrir([...outras, erro]), 'Esperando você');
    expect(cartoes(coluna)).toContain('Falhou');
    expect(cartoes(coluna)).toHaveLength(5);
    expect(coluna).toContain('Ver o que falhou');
  });

  it('limpa sem Fire, ou toda no ar, não volta por causa do erro', () => {
    expect(esperandoVoce([{ ...erro, arquivos_limpos: true }, { ...erro, ...noAr }], undefined)).toEqual([]);
  });
});
