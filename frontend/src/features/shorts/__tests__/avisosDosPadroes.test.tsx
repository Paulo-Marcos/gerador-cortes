import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { QueryClient } from '@tanstack/react-query';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { PadroesDoCorte } from '../PadroesDoCorte';
import { SEGUIR_O_PALCO_PADRAO, temPalcoProprio } from '../aplicarPalco';
import { porQueFoge } from '../resumoDosPadroes';
import { gravacaoKey } from '../trocarPadrao';
import type { ShortSugerido } from '../shortsApi';
import { shortsDoCorteKey } from '../useShortsDoCorte';

// O que o bloco dos padrões diz: nada de erro já superado, de "salvo" antes de ler, nem de palco apagado sem explicação.
// A rede é de mentira: cada pedido, de leitura ou gravação, espera a resposta que o teste der.

interface Pedido { metodo: string; url: string; responder: (status: number, corpo?: unknown) => Promise<void> }
const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = { pedidos: [] as { metodo: string; url: string; soltar: (r: Response) => void }[] };
  globalThis.fetch = ((pedido: Request) =>
    new Promise<Response>((soltar) => {
      estado.pedidos.push({ metodo: pedido.method, url: pedido.url, soltar });
    })) as typeof fetch;
  return estado;
});

/** A lista de trechos: o endereço é o começo de vários outros, e só vale inteiro. */
const TRECHOS = '/shorts/corte/c1';

/** O primeiro pedido ainda sem resposta daquele método e endereço. */
function pedido(metodo: string, trecho: string): Pedido {
  const achado = h.pedidos.find((p) => p.metodo === metodo && (p.url.endsWith(trecho) || (trecho !== TRECHOS && p.url.includes(trecho))));
  if (!achado) throw new Error(`sem pedido ${metodo} ${trecho}: ${h.pedidos.map((p) => `${p.metodo} ${p.url}`).join(', ')}`);
  h.pedidos.splice(h.pedidos.indexOf(achado), 1);
  return {
    ...achado,
    responder: async (status, corpo = {}) => {
      achado.soltar(new Response(JSON.stringify(corpo), { status }));
      await assentar();
    },
  };
}

const PALCOS = [
  { id: 'p1', nome: 'Rosto cheio', tipo: 'palco_short', payload: { arranjo: 'cheia', recortes: { pessoa: {} }, legenda_cor: '#ff5a72', legenda_y: 60 } },
  { id: 'p2', nome: 'Dividida', tipo: 'palco_short', payload: { arranjo: 'dividida' } },
];
const GANCHOS = [{ id: 'g1', nome: 'Amarelo' }, { id: 'g2', nome: 'Rosa' }];
const PALCO = { palco_padrao: 'p1', nome: 'Rosto cheio', disponiveis: PALCOS, customizados: 1 };
const GANCHO = { gancho_padrao: '', nome: 'Amarelo', payload: { cor: '#facc15', realce: 'caixa' }, disponiveis: GANCHOS, customizados: 0 };
const trecho = (id: string, mudancas: object = {}) =>
  ({ id, titulo: `Trecho ${id}`, ajustes_palco: {}, recortes_palco: {}, ...mudancas }) as ShortSugerido;

let tela: Tela;
let qc: QueryClient;

const DO_CORTE = { origem: 'nenhuma' };
const ARRANJOS = { arranjos: [{ chave: 'cheia', nome: 'Tela cheia' }, { chave: 'dividida', nome: 'Dividida' }] };

/** `semLer`: a leitura que ainda não chegou quando o bloco abre. */
async function montar(shorts: ShortSugerido[], palco: object = PALCO, gancho: object = GANCHO, semLer: readonly unknown[] = []) {
  qc = clienteSemRede((cliente) => {
    cliente.setQueryData(['shorts', 'palco-padrao', 'c1'], palco);
    cliente.setQueryData(['shorts', 'gancho-padrao', 'c1'], gancho);
    cliente.setQueryData(['shorts', 'gancho-padrao-do-canal'], 'g1');
    cliente.setQueryData(['layout-presets', 'palco_short'], PALCOS);
    cliente.setQueryData(['shorts', 'palco', 'arranjos', 'c1'], ARRANJOS);
    cliente.setQueryData(['shorts', 'palco', 'corte', 'c1'], DO_CORTE);
    cliente.setQueryData(shortsDoCorteKey('c1'), { shorts });
    if (semLer.length) cliente.removeQueries({ queryKey: semLer, exact: true });
  });
  // No navegador a gravação sem ninguém olhando some em cinco minutos; no node, nunca.
  qc.setDefaultOptions({ ...qc.getDefaultOptions(), mutations: { gcTime: 5 * 60_000 } });
  tela = await montarDialogo(<PadroesDoCorte corteId="c1" shorts={shorts} onIrAoTrecho={vi.fn()} onEditarPalco={vi.fn()} onEditarGancho={vi.fn()} />, qc);
}
const campo = (nome: string) => tela.achar((no) => no.props.name === nome)[0];
const selo = () => tela.achar((no) => no.props.role === 'status')[0].textContent;

beforeEach(() => {
  h.pedidos.length = 0;
  vi.clearAllMocks();
});
afterEach(async () => {
  await tela?.limpar();
});

it('a falha superada no editor não volta quando o registro esquece a que deu certo', async () => {
  await montar([trecho('a')]);
  await tela.digitar(campo('gancho_padrao'), 'g2');
  await pedido('PUT', 'gancho-padrao').responder(500, { detail: 'banco ocupado' });
  await pedido('GET', 'gancho-padrao').responder(200, GANCHO);
  expect(selo()).toBe('não salvou');

  const gravacoes = qc.getMutationCache();
  const noEditor = gravacoes.build(qc, { mutationKey: gravacaoKey('c1', 'gancho', 'padrao'), mutationFn: async () => 'ok' });
  await noEditor.execute(undefined);
  await assentar();
  expect(selo()).toBe('salvo');

  gravacoes.remove(noEditor);
  await assentar();
  expect(selo()).toBe('salvo');
  expect(tela.texto()).not.toContain('Não salvou');
});

it('a gravação antiga que falha depois da nova dar certo não volta, e a que ainda grava não sai do registro', async () => {
  await montar([trecho('a')]);
  const gravacoes = qc.getMutationCache();
  const gravar = (resposta: () => Promise<unknown>) => {
    const gravacao = gravacoes.build(qc, { mutationKey: gravacaoKey('c1', 'gancho', 'padrao'), mutationFn: resposta });
    return { gravacao, fim: gravacao.execute(undefined).catch(() => undefined) };
  };
  let falhar: (erro: Error) => void = () => undefined;
  const lenta = gravar(() => new Promise((_, recusar) => { falhar = recusar; }));
  const presa = gravar(() => new Promise(() => {}));
  const nova = gravar(async () => 'ok');
  await nova.fim;
  await assentar();
  falhar(new Error('banco ocupado'));
  await lenta.fim;
  await assentar();
  expect(gravacoes.getAll()).not.toContain(lenta.gravacao);
  expect(gravacoes.getAll()).toContain(presa.gravacao);
  gravacoes.remove(nova.gravacao);
  await assentar();
  expect(tela.texto()).not.toContain('Não salvou');
});

it('falhar de novo depois de dar certo volta a avisar', async () => {
  await montar([trecho('a')]);
  const gravar = async (resposta: () => Promise<unknown>) => {
    const gravacao = qc.getMutationCache().build(qc, { mutationKey: gravacaoKey('c1', 'palco', 'padrao'), mutationFn: resposta });
    await gravacao.execute(undefined).catch(() => undefined);
    await assentar();
  };
  await gravar(async () => 'ok');
  await gravar(() => Promise.reject(new Error('banco ocupado')));
  expect(selo()).toBe('não salvou');
  expect(tela.texto()).toContain('Não salvou: banco ocupado');
});

it('a lista de palcos ainda a caminho: o selo não diz "salvo" antes da linha', async () => {
  await montar([trecho('a')], PALCO, GANCHO, ['layout-presets', 'palco_short']);
  expect(tela.texto()).toContain('carregando…');
  expect(selo()).toBe('carregando…');
  await pedido('GET', '/presets/layout').responder(200, PALCOS);
  expect(selo()).toBe('salvo');
});

describe('o corte aponta para um palco que não está na lista', () => {
  const APAGADO = { ...PALCO, palco_padrao: 'apagado' };

  it('lida a lista, diz que ele não existe mais e o que fazer', async () => {
    await montar([trecho('a')], APAGADO);
    expect(tela.texto()).toContain('este palco não existe mais: escolha outro');
    expect(tela.texto()).toContain('não consegui ler: o palco não existe mais');
  });

  it('criado em outra aba: o servidor o conhece, e a lista velha não basta para dizer que sumiu', async () => {
    await montar([trecho('a')], { ...APAGADO, disponiveis: [...PALCOS, { id: 'apagado', nome: 'De outra aba' }] });
    expect(tela.texto()).not.toContain('não existe mais');
  });

  it('sem palco padrão, não há o que ter sumido', async () => {
    await montar([trecho('a')], { ...PALCO, palco_padrao: '' });
    expect(tela.texto()).not.toContain('não existe mais');
  });

  it('com a lista a caminho ou sem ler, não diz que sumiu', async () => {
    await montar([trecho('a')], APAGADO, GANCHO, ['layout-presets', 'palco_short']);
    expect(tela.texto()).not.toContain('não existe mais');
    await pedido('GET', '/presets/layout').responder(500, { detail: 'x' });
    expect(tela.texto()).not.toContain('não existe mais');
  });

  it('recém-criado, com a lista velha ainda na tela: relendo ou com a releitura falhando, não diz que sumiu', async () => {
    await montar([trecho('a')], APAGADO);
    void qc.invalidateQueries({ queryKey: ['layout-presets', 'palco_short'] });
    await assentar();
    expect(tela.texto()).not.toContain('não existe mais');
    await pedido('GET', '/presets/layout').responder(500, { detail: 'x' });
    expect(tela.texto()).not.toContain('não existe mais');
  });
});

describe('os recortes do trecho', () => {
  it('marcam o trecho, têm motivo, e "seguir o padrão" os limpa', () => {
    const proprio = trecho('a', { palco_preset: 'recorte' });
    expect(temPalcoProprio(proprio)).toBe(true);
    expect(porQueFoge(proprio, { palco: true, gancho: false })).toEqual(['recortes']);
    expect(SEGUIR_O_PALCO_PADRAO).toMatchObject({ palco_preset: '' });
  });

  it('dois campos do mesmo motivo contam uma vez, e o gancho vem por último', () => {
    const proprio = trecho('a', { gancho_cor: '#fff', legenda_y: 40, legenda_x: 40, recortes_palco: { pessoa: {} }, ajustes_palco: { pessoa: {} } });
    expect(porQueFoge(proprio, { palco: true, gancho: true })).toEqual(['tamanho das janelas', 'recortes', 'lugar da legenda', 'gancho']);
    expect(porQueFoge(proprio, { palco: false, gancho: true })).toEqual(['gancho']);
  });
});
