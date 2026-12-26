import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { detalheDaFalha, ehFalhaDeCarga, lerFalhaDeCarga, recarregarSeResponder } from '../falhaDaPagina';

// A janela aberta antes de o app ser recompilado pede arquivos que não existem mais. A leitura da
// falha decide entre recarregar sozinha (uma vez por versão nova) e contar ao operador o que houve.

const pagina = (entrada: string) =>
  `<!doctype html><html><head><script type="module" crossorigin src="/assets/${entrada}.js"></script></head></html>`;

const recarregar = vi.fn();
let guardado: Record<string, string>;
let servida: () => Promise<Response>;

/** A janela com a entrada `aberta` carregada. Uma recarga troca de janela, e o sessionStorage fica. */
function janela(aberta: string) {
  vi.stubGlobal('document', { querySelector: () => ({ getAttribute: () => `/assets/${aberta}.js` }) });
}
const serve = (entrada: string) => {
  servida = async () => new Response(pagina(entrada));
};

beforeEach(() => {
  recarregar.mockClear();
  guardado = {};
  vi.stubGlobal('sessionStorage', {
    getItem: (c: string) => guardado[c] ?? null,
    setItem: (c: string, v: string) => void (guardado[c] = v),
  });
  vi.stubGlobal('window', globalThis);
  vi.stubGlobal('location', { reload: recarregar, href: 'http://localhost:4300/temas' });
  vi.stubGlobal('fetch', vi.fn(() => servida()));
  janela('index-velha');
  serve('index-nova');
});
afterEach(() => vi.unstubAllGlobals());

const ler = (emAndamento = 0) => lerFalhaDeCarga(() => emAndamento);

describe('o app foi atualizado com a janela aberta', () => {
  it('recarrega sozinho, uma vez', async () => {
    expect(await ler()).toBe('atualizado');
    expect(recarregar).toHaveBeenCalledTimes(1);
  });

  it('pergunta ao servidor, e não ao cache do navegador', async () => {
    await ler();
    expect(fetch).toHaveBeenCalledWith('/', expect.objectContaining({ cache: 'no-store' }));
  });

  it('se a falha volta logo depois da recarga, não recarrega outra vez: conta o que houve', async () => {
    await ler();
    expect(await ler()).toBe('atualizado');
    expect(recarregar).toHaveBeenCalledTimes(1);
  });

  it('a trava é daquela versão: a próxima atualização recarrega de novo', async () => {
    await ler();
    janela('index-nova');
    serve('index-mais-nova');
    await ler();
    expect(recarregar).toHaveBeenCalledTimes(2);
  });

  it('com gravação ou envio em andamento não recarrega: a escolha é do operador', async () => {
    expect(await ler(1)).toBe('atualizado');
    expect(recarregar).not.toHaveBeenCalled();
    // E a vez não foi gasta: terminado o envio, a recarga automática ainda vale.
    await ler(0);
    expect(recarregar).toHaveBeenCalledTimes(1);
  });

  it('o andamento é lido na hora de recarregar, e não quando a falha apareceu', async () => {
    let emAndamento = 0;
    servida = async () => {
      emAndamento = 1;
      return new Response(pagina('index-nova'));
    };
    await lerFalhaDeCarga(() => emAndamento);
    expect(recarregar).not.toHaveBeenCalled();
  });

  it('se o operador foi para outra página durante a leitura, não recarrega', async () => {
    await lerFalhaDeCarga(() => 0, () => false);
    expect(recarregar).not.toHaveBeenCalled();
  });

  it('sem onde guardar a trava, não arrisca o laço', async () => {
    vi.stubGlobal('sessionStorage', {
      getItem: () => null,
      setItem: () => {
        throw new Error('bloqueado');
      },
    });
    expect(await ler()).toBe('atualizado');
    expect(recarregar).not.toHaveBeenCalled();
  });
});

describe('a página não carregou por outro motivo', () => {
  it.each([
    ['o servidor parado', async () => Promise.reject(new TypeError('Failed to fetch'))],
    ['o build pela metade, sem a página de entrada', async () => new Response('', { status: 404 })],
  ])('%s: o app não está respondendo', async (_, resposta) => {
    servida = resposta;
    expect(await ler()).toBe('sem-resposta');
    expect(recarregar).not.toHaveBeenCalled();
  });

  it('a mesma versão no ar, sem o arquivo da página: não é atualização', async () => {
    serve('index-velha');
    expect(await ler()).toBe('nao-carregou');
    expect(recarregar).not.toHaveBeenCalled();
  });
});

describe('o botão Recarregar', () => {
  it('recarrega quando o app responde', async () => {
    expect(await recarregarSeResponder()).toBe(true);
    expect(recarregar).toHaveBeenCalledTimes(1);
  });

  it('com o app parado fica na tela, em vez de cair no erro do navegador', async () => {
    servida = async () => Promise.reject(new TypeError('Failed to fetch'));
    expect(await recarregarSeResponder()).toBe(false);
    expect(recarregar).not.toHaveBeenCalled();
  });
});

describe('que erro é este', () => {
  it.each([
    'Failed to fetch dynamically imported module: http://localhost:4300/assets/TemasPage-DVPt7aXy.js',
    'error loading dynamically imported module: http://localhost:4300/assets/TemasPage-DVPt7aXy.js',
    'Importing a module script failed.',
    'Unable to preload CSS for /assets/TemasPage-DVPt7aXy.css',
  ])('falha de carga: %s', (mensagem) => {
    expect(ehFalhaDeCarga(new TypeError(mensagem))).toBe(true);
  });

  it('erro de código e falha de rede da API não são falha de carga', () => {
    expect(ehFalhaDeCarga(new TypeError("Cannot read properties of undefined (reading 'id')"))).toBe(false);
    expect(ehFalhaDeCarga(new TypeError('Failed to fetch'))).toBe(false);
    expect(ehFalhaDeCarga(undefined)).toBe(false);
  });

  it('o detalhe técnico leva o endereço, a versão aberta e o erro', () => {
    const detalhe = detalheDaFalha(new Error('quebrou aqui'));
    expect(detalhe).toContain('http://localhost:4300/temas');
    expect(detalhe).toContain('/assets/index-velha.js');
    expect(detalhe).toContain('quebrou aqui');
    expect(detalheDaFalha('texto solto')).toContain('texto solto');
  });
});
