import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// D-1159: a filmstrip pede o plano pelo cliente gerado e monta o endereço do sprite.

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

describe('faixa de quadros', () => {
  it('pede o plano da faixa do corte', async () => {
    const { faixaDeQuadrosApi } = await import('../faixaDeQuadros');

    await faixaDeQuadrosApi.obter('c1');

    expect(chamadas[0].method).toBe('GET');
    expect(chamadas[0].url).toBe('http://api.test/api/cortes/c1/faixa-de-quadros');
  });

  it('o sprite leva a versão no endereço', async () => {
    const { imagemDaFaixaUrl } = await import('../faixaDeQuadros');

    expect(imagemDaFaixaUrl('c1', '0123456789')).toBe(
      'http://api.test/api/cortes/c1/faixa-de-quadros/0123456789.jpg',
    );
  });
});
