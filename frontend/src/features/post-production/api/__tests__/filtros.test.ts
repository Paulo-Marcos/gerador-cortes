import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// D-722: os filtros saíram de lib/api.ts para a feature, sobre o cliente gerado.

let chamadas: Request[] = [];

beforeEach(() => {
  chamadas = [];
  vi.resetModules();
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  vi.stubGlobal(
    'fetch',
    vi.fn(async (pedido: Request) => {
      chamadas.push(pedido);
      return new Response('{}', { status: 200 });
    }),
  );
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

const filtros = async () => (await import('../filtros')).filtrosApi;

describe('filtrosApi sobre o cliente gerado', () => {
  it('lista os filtros do catálogo', async () => {
    await (await filtros()).listarFiltros();

    expect(chamadas[0].url).toBe('http://api.test/api/export/filtros');
  });
});
