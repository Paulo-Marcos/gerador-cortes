import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { QueryClient } from '@tanstack/react-query';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { corteKey } from '@/shared/chavesDeCache';
import { PadroesDoCorte } from '../PadroesDoCorte';
import { origemDasJanelas, porQueFoge, resumoDaLegenda, resumoDoGancho } from '../resumoDosPadroes';
import type { ShortSugerido } from '../shortsApi';

// O bloco dos padrões do corte: o que vale, de onde vem, se está salvo e quem não segue.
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

/** O primeiro pedido ainda sem resposta daquele método e endereço. */
function pedido(metodo: string, trecho: string): Pedido {
  const achado = h.pedidos.find((p) => p.metodo === metodo && p.url.includes(trecho));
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
const editarPalco = vi.fn();
const irAoTrecho = vi.fn();

async function montar(shorts: ShortSugerido[], palco: object = PALCO, gancho: object = GANCHO) {
  qc = clienteSemRede((cliente) => {
    cliente.setQueryData(['shorts', 'palco-padrao', 'c1'], palco);
    cliente.setQueryData(['shorts', 'gancho-padrao', 'c1'], gancho);
    cliente.setQueryData(['shorts', 'gancho-padrao-do-canal'], 'g1');
    cliente.setQueryData(['layout-presets', 'palco_short'], PALCOS);
    cliente.setQueryData(['shorts', 'palco', 'arranjos', 'c1'], {
      arranjos: [{ chave: 'cheia', nome: 'Tela cheia' }, { chave: 'dividida', nome: 'Dividida' }],
    });
    cliente.setQueryData(['shorts', 'palco', 'corte', 'c1'], { origem: 'nenhuma' });
  });
  tela = await montarDialogo(
    <PadroesDoCorte corteId="c1" shorts={shorts} onIrAoTrecho={irAoTrecho} onEditarPalco={editarPalco} onEditarGancho={vi.fn()} />,
    qc,
  );
}
const campo = (nome: string) => tela.achar((no) => no.props.name === nome)[0];
const botao = (rotulo: string) => tela.achar((no) => no.props['aria-label'] === rotulo && no.nodeName === 'BUTTON')[0];
const selo = () => tela.achar((no) => no.props.role === 'status')[0].textContent;

beforeEach(() => {
  h.pedidos.length = 0;
  vi.clearAllMocks();
});
afterEach(async () => {
  await tela?.limpar();
});

describe('o que vale e de onde vem', () => {
  it('as três linhas dizem o valor em palavras e a origem dele', async () => {
    await montar([trecho('a')]);
    const texto = tela.texto();
    expect(texto).toContain('Tela cheia — janelas recortadas no palco');
    expect(texto).toContain('rosa · fonte do canal · base a 60%');
    expect(texto).toContain('vem do palco “Rosto cheio”');
    expect(texto).toContain('amarelo · Caixa · 2,5 s — do canal');
  });

  it('sem palco padrão, a legenda é a do canal e não há o que ajustar', async () => {
    await montar([trecho('a')], { ...PALCO, palco_padrao: '', nome: '' });
    expect(tela.texto()).toContain('cor do canal');
    expect(tela.texto()).toContain('a do canal');
    expect(botao('Editar a legenda padrão').props.disabled).toBe(true);
    expect(botao('Editar a legenda padrão').props.title).toContain('Escolha ou crie um palco');
  });

  it('o lápis da legenda abre o palco de onde ela vem', async () => {
    await montar([trecho('a')]);
    await tela.disparar(botao('Editar a legenda padrão'), 'onClick');
    expect(editarPalco).toHaveBeenCalledWith('p1');
  });

  it('sem trecho, o editor de palco fica travado com o motivo', async () => {
    await montar([]);
    for (const nome of ['Editar o palco padrão', 'Criar um palco novo', 'Editar a legenda padrão']) {
      expect(botao(nome).props.disabled).toBe(true);
      expect(botao(nome).props.title).toContain('Crie um trecho antes');
    }
  });

  it('o preset que não mexe na legenda não é a origem dela', () => {
    expect(resumoDaLegenda({}).doPalco).toBe(false);
    expect(resumoDaLegenda({ legenda_y: 50 }).doPalco).toBe(true);
    expect(resumoDoGancho(null)).toBe('branco · Véu · 2,5 s');
    expect(origemDasJanelas({}, 'nenhuma')).toBe('nenhuma janela marcada');
    expect(origemDasJanelas({}, 'corte')).toBe('janelas marcadas no corte');
  });
});

describe('salvamento', () => {
  it('a escolha aparece no clique, e o selo só diz salvo com a tela relida', async () => {
    await montar([trecho('a')]);
    expect(selo()).toBe('salvo');
    await tela.digitar(campo('palco_padrao'), 'p2');
    expect(campo('palco_padrao').props.value).toBe('p2');
    expect(tela.texto()).toContain('Dividida — ');
    expect(selo()).toBe('salvando…');

    await pedido('PUT', 'palco-padrao').responder(200);
    expect(selo()).toBe('salvando…');
    await pedido('GET', 'palco-padrao').responder(200, { ...PALCO, palco_padrao: 'p2', nome: 'Dividida' });
    expect(campo('palco_padrao').props.value).toBe('p2');
    expect(selo()).toBe('salvo');
  });

  it('a gravação que falha devolve o anterior e o selo diz que não salvou', async () => {
    await montar([trecho('a')]);
    await tela.digitar(campo('palco_padrao'), 'p2');
    await pedido('PUT', 'palco-padrao').responder(500, { detail: 'banco ocupado' });
    expect(campo('palco_padrao').props.value).toBe('p1');
    expect(selo()).toBe('não salvou');
    expect(tela.texto()).toContain('Não salvou: banco ocupado');
  });

  it('sair da tela antes da resposta não perde o palco que o preset leva ao corte', async () => {
    const palco = { nome: { visivel: true } };
    await montar([trecho('a')]);
    qc.setQueryData(corteKey('c1'), { id: 'c1', projeto_id: 'live1' });
    qc.setQueryData(['layout-presets', 'palco_short'], [PALCOS[0], { ...PALCOS[1], payload: { palco } }]);
    await assentar();
    await tela.digitar(campo('palco_padrao'), 'p2');
    await tela.limpar();
    await pedido('PUT', 'palco-padrao').responder(200);
    expect(h.pedidos.filter((p) => p.metodo === 'PUT')).toHaveLength(1);
  });

  it('gancho: enquanto o servidor não resolve a aparência, a linha não mostra a antiga', async () => {
    await montar([trecho('a')]);
    await tela.digitar(campo('gancho_padrao'), 'g2');
    expect(campo('gancho_padrao').props.value).toBe('g2');
    expect(tela.texto()).not.toContain('amarelo · Caixa');
    await pedido('PUT', 'gancho-padrao').responder(200);
    expect(selo()).toBe('salvando…');
    await pedido('GET', 'gancho-padrao').responder(200, { ...GANCHO, gancho_padrao: 'g2', nome: 'Rosa', payload: { cor: '#ff5a72' } });
    expect(tela.texto()).toContain('rosa · Véu · 2,5 s — escolhido neste corte');
    expect(selo()).toBe('salvo');
  });

  it('a estrela responde no clique e não aceita o segundo antes da resposta', async () => {
    await montar([trecho('a')], PALCO, { ...GANCHO, gancho_padrao: 'g2' });
    const estrela = () => botao('Usar como gancho padrão do canal');
    expect(estrela().props['aria-pressed']).toBe(false);
    await tela.disparar(estrela(), 'onClick');
    expect(estrela().props['aria-pressed']).toBe(true);
    expect(estrela().props.disabled).toBe(true);
    expect(selo()).toBe('salvando…');
  });
});

describe('quem não segue', () => {
  it('lista o trecho com o motivo, e o clique leva até ele', async () => {
    await montar([trecho('a'), trecho('b', { legenda_y: 40 }), trecho('c', { arranjo_palco: 'cheia', gancho_cor: '#fff' })]);
    const texto = tela.texto();
    expect(texto).toContain('2 de 3 trechos fogem do padrão');
    expect(texto).toContain('lugar da legenda');
    expect(texto).toContain('palco, gancho');
    await tela.disparar(tela.achar((no) => no.props.title === 'Ir ao trecho 2')[0], 'onClick');
    expect(irAoTrecho).toHaveBeenCalledWith('b');
  });

  it('todos seguindo, diz isso', async () => {
    await montar([trecho('a')]);
    expect(tela.texto()).toContain('Todos os trechos seguem os padrões.');
  });

  it('sem padrão nenhum no corte não há de que fugir', async () => {
    await montar([trecho('a', { legenda_y: 40 })], { ...PALCO, palco_padrao: '' }, { ...GANCHO, nome: '', payload: {} });
    expect(tela.texto()).not.toContain('foge');
    expect(tela.texto()).not.toContain('seguem os padrões');
  });

  it.each([
    ['arranjo_palco', 'cheia', 'palco'],
    ['janela_cheia', 'pessoa', 'palco'],
    ['ajustes_palco', { pessoa: {} }, 'tamanho das janelas'],
    ['recortes_palco', { pessoa: {} }, 'recortes'],
    ['palco_preset', 'x', 'recortes'],
    ['fundo_editorial', 'papel', 'fundo'],
    ['legenda_cor', '#fff', 'cor da legenda'],
    ['legenda_fonte', 'Anton', 'fonte da legenda'],
    ['legenda_x', 40, 'lugar da legenda'],
    ['legenda_largura', 40, 'lugar da legenda'],
    ['gancho_ate_seg', 3, 'gancho'],
  ])('%s próprio aparece como "%s" → %s', (nome, valor, motivo) => {
    expect(porQueFoge(trecho('a', { [nome]: valor }), { palco: true, gancho: true })).toEqual([motivo]);
  });
});

it('padrões que não carregam: a tela diz, e tentar de novo pede outra vez', async () => {
  await montar([trecho('a')]);
  qc.removeQueries({ queryKey: ['shorts', 'palco-padrao', 'c1'] });
  await tela.limpar();
  h.pedidos.length = 0;
  tela = await montarDialogo(
    <PadroesDoCorte corteId="c1" shorts={[trecho('a')]} onIrAoTrecho={irAoTrecho} onEditarPalco={editarPalco} onEditarGancho={vi.fn()} />,
    qc,
  );
  await pedido('GET', 'palco-padrao').responder(500, { detail: 'x' });
  expect(tela.texto()).toContain('Não consegui carregar os padrões.');
  await tela.disparar(tela.botao('tentar de novo'), 'onClick');
  await pedido('GET', 'palco-padrao').responder(200, PALCO);
  expect(tela.texto()).toContain('Tela cheia');
});
