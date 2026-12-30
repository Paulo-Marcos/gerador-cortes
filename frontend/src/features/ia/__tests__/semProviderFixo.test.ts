import { readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// RN-89: sem escolha no clique, a tela não manda IA nenhuma, e o backend usa a da etapa.

const RAIZ = join(__dirname, '../../..');
// Onde "claude" como reserva é só o que se MOSTRA antes de a configuração chegar.
const ONDE_PODE = ['lib/providerIa.ts'];

function arquivos(pasta: string): string[] {
  return readdirSync(pasta, { withFileTypes: true }).flatMap((item) => {
    const caminho = join(pasta, item.name);
    if (item.isDirectory()) return item.name === '__tests__' ? [] : arquivos(caminho);
    return /\.tsx?$/.test(item.name) ? [caminho] : [];
  });
}

describe('nenhuma tela escolhe a IA pelo operador', () => {
  it('sem "claude" como padrão, reserva ou disparo', () => {
    const fixo = /(\?\?|[^=!]=|mutate(Async)?\(|gerarPost\()\s*'(claude|gemini)'(?!\s*\|)/;
    const achados = arquivos(RAIZ).flatMap((caminho) => {
      const nome = relative(RAIZ, caminho).replaceAll('\\', '/');
      if (ONDE_PODE.includes(nome)) return [];
      return readFileSync(caminho, 'utf-8')
        .split('\n')
        .flatMap((linha, i) => (fixo.test(linha) ? [`${nome}:${i + 1}: ${linha.trim()}`] : []));
    });
    // "Refazer com o Gemini/Claude" no menu do TikTok é o operador escolhendo pelo nome.
    expect(achados.filter((a) => !a.includes("rotulo: 'Refazer com o"))).toEqual([]);
  });
});

describe('o pedido que sai', () => {
  beforeEach(() => {
    vi.resetModules();
    vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  });
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });
  const geracao = async () => (await import('../api/geracao')).geracaoIaApi;
  const cadeia = async () => (await import('@/features/cadeia-da-analise/api')).cadeiaApi;

  async function urlDe(pedir: () => Promise<unknown>): Promise<URL> {
    const fetch = vi.fn(async (_pedido: Request) => Response.json({}));
    vi.stubGlobal('fetch', fetch);
    await pedir();
    return new URL(fetch.mock.calls[0][0].url);
  }

  it('sem escolha, vai sem provider', async () => {
    const url = await urlDe(async () => (await geracao()).gerarCenasClaude('c1'));
    expect(url.searchParams.has('provider')).toBe(false);
  });

  it('com a escolha, vai com ela', async () => {
    const url = await urlDe(async () => (await geracao()).gerarCenasClaude('c1', 'gemini'));
    expect(url.searchParams.get('provider')).toBe('gemini');
  });

  it('"As duas" pede as duas, seja qual for a escolha do canal', async () => {
    const url = await urlDe(async () => (await cadeia()).pedir('p1', true));
    expect(url.searchParams.get('as_duas')).toBe('true');
  });
});
