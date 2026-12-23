import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { FaixaDaConferencia } from '../FaixaDaConferencia';
import { PainelPublicacao } from '../PainelPublicacao';
import { SeloDaLegenda } from '../SeloDaLegenda';
import type { ConferenciaDoShort } from '../conferenciaDaLegenda';
import type { ShortPronto, ShortSugerido } from '../shortsApi';
import { CONFERENCIA_KEY, intervaloDaLeitura } from '../useConferenciaDaLegenda';
import { PRONTOS_KEY } from '../useShortsProntos';

// RN-56: o selo mora onde se escolhe e se publica, e os botões chegam à rota certa. A rede
// é de mentira: anota os POST e devolve ao GET o que o teste mandar.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = { pedidos: [] as { rota: string; corpo: unknown }[], falha: false };
  globalThis.fetch = (async (pedido: Request) => {
    if (estado.falha) return new Response('{"detail":"a fila caiu"}', { status: 500 });
    if (pedido.method !== 'POST') return new Promise<Response>(() => {});
    const texto = await pedido.text();
    estado.pedidos.push({ rota: new URL(pedido.url).pathname, corpo: texto ? JSON.parse(texto) : null });
    return new Response('{"na_fila":1,"parada":true}', { status: 200 });
  }) as typeof fetch;
  return estado;
});
vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));

const { default: ShortsProntosPage } = await import('../ShortsProntosPage');

const ROTA = '/api/shorts/conferencia-da-legenda';
const linha = (short_id: string, parcial: Partial<ConferenciaDoShort> = {}): ConferenciaDoShort => ({
  short_id,
  situacao: 'sincronizada',
  motivo: '',
  desvio_ms: 0,
  padrao: '',
  comeca_em_seg: 0,
  palavras_casadas: 40,
  palavras_da_legenda: 50,
  fonte_da_legenda: 'asr_local',
  renderizar_resolve: false,
  ...parcial,
});
const FORA = { situacao: 'fora', desvio_ms: 400, padrao: 'constante', renderizar_resolve: true, fonte_da_legenda: '' } as const;
const pronto = (id: string) =>
  ({
    id,
    corte_id: `corte-${id}`,
    corte_numero: 1,
    numero: 1,
    titulo: `Short ${id}`,
    duracao_seg: 30,
    publicadas: [],
    pendentes: ['tiktok'],
    post: { gerado: true, titulo: 'Post', hashtags: 1 },
    capa: { tem_capa: true, instante_seg: 0 },
  }) as unknown as ShortPronto;

let tela: Tela;
beforeEach(() => {
  h.pedidos = [];
  h.falha = false;
});
afterEach(async () => {
  await tela?.limpar();
});

async function abrir(no: React.ReactNode, shorts: ConferenciaDoShort[] | null, fila = {}) {
  tela = await montarDialogo(
    <MemoryRouter>{no}</MemoryRouter>,
    clienteSemRede((qc) => {
      if (shorts) qc.setQueryData(CONFERENCIA_KEY, { shorts, conferindo: false, feitos: 0, total: 0, ...fila });
      qc.setQueryData(PRONTOS_KEY, { shorts: [pronto('a'), pronto('b')] });
      qc.setQueryData(['shorts', 'publicacao', 'a'], { pacotes: [] });
    }),
  );
}
const clicar = async (rotulo: string) => {
  await tela.disparar(tela.botao(rotulo), 'onClick');
  await assentar();
};
const temBotao = (rotulo: string) =>
  tela.achar((n) => n.nodeName === 'BUTTON' && n.textContent.trim() === rotulo).length > 0;

describe('o selo de um short', () => {
  it('fora do tempo: diz o quanto, o que fazer e deixa conferir de novo', async () => {
    await abrir(<SeloDaLegenda shortId="a" />, [linha('a', FORA)]);
    expect(tela.texto()).toContain('legenda adiantada 0,4 s');
    expect(tela.texto()).toContain('Renderizar de novo deve resolver');

    await clicar('Conferir a legenda de novo');
    expect(h.pedidos).toEqual([{ rota: ROTA, corpo: { short_ids: ['a'] } }]);
  });

  it('enquanto espera, não oferece outro pedido', async () => {
    await abrir(<SeloDaLegenda shortId="a" />, [linha('a', { situacao: 'na_fila' })]);
    expect(tela.texto()).toContain('legenda na fila');
    expect(tela.achar((n) => n.nodeName === 'BUTTON')).toHaveLength(0);
  });

  it('sem resposta ainda, diz que está lendo', async () => {
    await abrir(<SeloDaLegenda shortId="a" />, null);
    expect(tela.texto()).toContain('Lendo a conferência');
  });

  it('com a leitura em erro, mostra o motivo e não um selo', async () => {
    h.falha = true;
    await abrir(<SeloDaLegenda shortId="a" />, null);
    await assentar();
    expect(tela.texto()).toContain('a fila caiu');
    expect(tela.texto()).not.toContain('não conferida');
  });

  it('aparece no painel de publicar', async () => {
    const short = { id: 'a', titulo: 'Short a' } as ShortSugerido;
    await abrir(<PainelPublicacao short={short} corteId="c" onEscreverPost={vi.fn()} onEscolherCapa={vi.fn()} />, [
      linha('a', FORA),
    ]);
    expect(tela.texto()).toContain('legenda adiantada 0,4 s');
  });
});

describe('a faixa dos prontos', () => {
  const faixa = <FaixaDaConferencia prontos={[pronto('a'), pronto('b')]} />;

  it('confere só os que faltam', async () => {
    await abrir(faixa, [linha('a')]);
    await clicar('Conferir 1 legenda');
    expect(h.pedidos).toEqual([{ rota: ROTA, corpo: { short_ids: ['b'] } }]);
  });

  it('lista quem ficou fora, com o caminho para renderizar de novo', async () => {
    await abrir(faixa, [linha('a', FORA), linha('b')]);
    expect(tela.texto()).toContain('Legendas: 1 fora do tempo da voz · 1 no tempo da voz');
    const links = tela.achar((n) => n.nodeName === 'A');
    expect(links.map((l) => l.textContent)).toEqual(['Short a']);
    expect(links[0].props.href).toBe('/shorts/corte-a/workspace');
    expect(temBotao('Parar a conferência')).toBe(false);
  });

  it('em andamento, mostra quantos foram e deixa parar', async () => {
    const esperando = [linha('a', { situacao: 'conferindo' }), linha('b', { situacao: 'na_fila' })];
    await abrir(faixa, esperando, { conferindo: true, feitos: 3, total: 5 });
    expect(tela.texto()).toContain('Conferindo a legenda: 3 de 5');
    await clicar('Parar a conferência');
    expect(h.pedidos).toEqual([{ rota: `${ROTA}/parar`, corpo: null }]);
  });
});

it('a tela dos prontos tem a faixa e um selo por cartão', async () => {
  await abrir(<ShortsProntosPage />, [linha('a', FORA), linha('b')]);
  expect(tela.texto()).toContain('Legendas: 1 fora do tempo da voz');
  expect(tela.texto()).toContain('Renderizar de novo deve resolver');
  expect(tela.texto()).toContain('legenda no tempo da voz');
});

it('acompanha de perto enquanto confere e segue perguntando parada, porque o render começa a conferência sozinho', () => {
  expect(intervaloDaLeitura(true)).toBeLessThanOrEqual(3_000);
  expect(intervaloDaLeitura(false)).toBeGreaterThan(intervaloDaLeitura(true));
  expect(intervaloDaLeitura(undefined)).toBeLessThanOrEqual(30_000);
});

it.each([true, false])('a leitura da tela usa esse intervalo (conferindo: %s)', async (conferindo) => {
  const qc = clienteSemRede((c) => c.setQueryData(CONFERENCIA_KEY, { shorts: [], conferindo, feitos: 0, total: 0 }));
  tela = await montarDialogo(<SeloDaLegenda shortId="a" />, qc);
  const leitura = qc.getQueryCache().find({ queryKey: CONFERENCIA_KEY })!;
  const intervalo = leitura.observers[0].options.refetchInterval as (q: typeof leitura) => number;
  expect(intervalo(leitura)).toBe(intervaloDaLeitura(conferindo));
});
