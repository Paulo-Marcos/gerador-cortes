import { useEffect, useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { QueryClient } from '@tanstack/react-query';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { corteKey } from '@/shared/chavesDeCache';
import { PadroesDoCorte } from '../PadroesDoCorte';
import { origemDasJanelas, porQueFoge, resumoDaLegenda, resumoDoGancho } from '../resumoDosPadroes';
import type { ShortSugerido } from '../shortsApi';
import { shortsDoCorteKey } from '../useShortsDoCorte';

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
const editarPalco = vi.fn();
const irAoTrecho = vi.fn();

/** Sai da tela dos shorts, e volta, sem fechar o app. */
let mostrar: (aberta: boolean) => void;
function Pagina({ shorts }: { shorts: ShortSugerido[] }) {
  const [aberta, setAberta] = useState(true);
  useEffect(() => {
    mostrar = setAberta;
  }, []);
  return aberta && <PadroesDoCorte corteId="c1" shorts={shorts} onIrAoTrecho={irAoTrecho} onEditarPalco={editarPalco} onEditarGancho={vi.fn()} />;
}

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
  tela = await montarDialogo(<Pagina shorts={shorts} />, qc);
}
const campo = (nome: string) => tela.achar((no) => no.props.name === nome)[0];
const botao = (rotulo: string) => tela.achar((no) => no.props['aria-label'] === rotulo && no.nodeName === 'BUTTON')[0];
/** A releitura da lista de trechos, que toda gravação dos padrões pede. */
const relerTrechos = () => pedido('GET', TRECHOS).responder(200, { shorts: [] });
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
    expect(selo()).toBe('salvando…');
    await relerTrechos();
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
    await relerTrechos();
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

describe('a gravação deu certo, mas a releitura falhou', () => {
  it('palco: a linha fica com o que foi gravado, o selo não diz salvo, e tentar de novo resolve', async () => {
    await montar([trecho('a')]);
    await tela.digitar(campo('palco_padrao'), 'p2');
    await pedido('PUT', 'palco-padrao').responder(200);
    await pedido('GET', 'palco-padrao').responder(500);
    await relerTrechos();
    expect(campo('palco_padrao').props.value).toBe('p2');
    expect(selo()).toBe('não conferido');
    expect(tela.texto()).toContain('o que aparece pode estar desatualizado');
    await tela.disparar(tela.botao('tentar de novo'), 'onClick');
    await pedido('GET', 'palco-padrao').responder(200, { ...PALCO, palco_padrao: 'p2' });
    expect(selo()).toBe('salvo');
  });

  it('gancho: não mostra a aparência do anterior como se fosse a do novo', async () => {
    await montar([trecho('a')]);
    await tela.digitar(campo('gancho_padrao'), 'g2');
    await pedido('PUT', 'gancho-padrao').responder(200);
    await pedido('GET', 'gancho-padrao').responder(500);
    await relerTrechos();
    expect(campo('gancho_padrao').props.value).toBe('g2');
    expect(tela.texto()).toContain('não consegui ler como ele está');
    expect(tela.texto()).not.toContain('amarelo · Caixa');
    expect(selo()).toBe('não conferido');
  });

  it('depois de uma gravação que falhou, quem diz o que ficou é o servidor', async () => {
    await montar([trecho('a')]);
    await tela.digitar(campo('palco_padrao'), 'p2');
    await pedido('PUT', 'palco-padrao').responder(500);
    await pedido('GET', 'palco-padrao').responder(200, { ...PALCO, palco_padrao: 'p2' });
    expect(campo('palco_padrao').props.value).toBe('p2');
  });
});

describe('o preset recém-criado, com a lista ainda sem ele', () => {
  it.each([
    ['palco_padrao', { ...PALCO, palco_padrao: 'novo' }, GANCHO],
    ['gancho_padrao', PALCO, { ...GANCHO, gancho_padrao: 'novo' }],
  ])('%s: o select fica nele, e não em "cada trecho decide"', async (nome, palco, gancho) => {
    await montar([trecho('a')], palco, gancho);
    expect(campo(nome).props.value).toBe('novo');
    expect(tela.achar((no) => no.nodeName === 'OPTION' && no.props.value === 'novo').map((no) => no.textContent)).toEqual(['nome não lido']);
  });

  it('a linha e a legenda não inventam o palco que não leram', async () => {
    await montar([trecho('a')], { ...PALCO, palco_padrao: 'novo' });
    expect(tela.texto()).toContain('não consegui ler');
    expect(tela.texto()).not.toContain('o app monta pelo que há no quadro');
    expect(tela.texto()).not.toContain('cor do canal');
  });
});

it('sair e voltar depois de uma gravação que falhou: o motivo continua escrito', async () => {
  await montar([trecho('a')]);
  await tela.digitar(campo('gancho_padrao'), 'g2');
  await pedido('PUT', 'gancho-padrao').responder(500, { detail: 'banco ocupado' });
  await pedido('GET', 'gancho-padrao').responder(200, GANCHO);
  await tela.limpar();
  tela = await montarDialogo(
    <PadroesDoCorte corteId="c1" shorts={[trecho('a')]} onIrAoTrecho={irAoTrecho} onEditarPalco={editarPalco} onEditarGancho={vi.fn()} />,
    qc,
  );
  expect(selo()).toBe('não salvou');
  expect(tela.texto()).toContain('Não salvou: banco ocupado');
});

it('os dois "fazer todos seguirem" dizem o que cada um devolve', async () => {
  await montar([trecho('a')], PALCO, { ...GANCHO, customizados: 1 });
  expect(botao('fazer todos seguirem o palco')).toBeDefined();
  expect(botao('fazer todos seguirem o gancho')).toBeDefined();
});

describe('o que ainda não chegou não vira valor', () => {
  it.each([
    ['a lista de palcos', ['layout-presets', 'palco_short'], '/presets/layout', 'o app monta pelo que há no quadro'],
    ['a lista de arranjos', ['shorts', 'palco', 'arranjos', 'c1'], 'arranjos', 'o app monta pelo que há no quadro'],
  ])('%s: a linha diz que está carregando, e depois que não leu', async (_, chave, url, falso) => {
    await montar([trecho('a')], PALCO, GANCHO, chave);
    expect(tela.texto()).toContain('carregando…');
    expect(tela.texto()).not.toContain(falso);
    expect(tela.texto()).toContain('Legenda');
    await pedido('GET', url).responder(500);
    expect(tela.texto()).toContain('não consegui ler');
    expect(tela.texto()).not.toContain(falso);
    expect(tela.texto()).not.toContain('outro estilo');
    expect(tela.texto()).toContain('tentar de novo');
    expect(selo()).toBe('não conferido');
  });

  it('sem saber o gancho do canal, não diz que ele não tem padrão', async () => {
    await montar([trecho('a')], PALCO, GANCHO, ['shorts', 'gancho-padrao-do-canal']);
    expect(tela.texto()).toContain('— do canal');
    expect(tela.texto()).not.toContain('o de sempre');
    expect(botao('Usar como gancho padrão do canal').props.title).toContain('carregando…');
    await pedido('GET', 'padrao-do-canal').responder(500);
    expect(botao('Editar o gancho padrão').props.title).toContain('não consegui ler');
  });
});

describe('duas gravações ao mesmo tempo', () => {
  it('a releitura pedida pela estrela não devolve o select ao gancho antigo', async () => {
    const antigo = { ...GANCHO, gancho_padrao: 'g1' };
    await montar([trecho('a')], PALCO, antigo);
    await tela.digitar(campo('gancho_padrao'), 'g2');
    await tela.disparar(botao('Usar como gancho padrão do canal'), 'onClick');
    await pedido('PUT', 'padrao-do-canal').responder(200);
    await pedido('GET', '/gancho-padrao').responder(200, antigo);
    expect(campo('gancho_padrao').props.value).toBe('g2');
    expect(campo('gancho_padrao').props.disabled).toBe(true);
    expect(selo()).toBe('salvando…');
  });

  it('a estrela só diz salvo depois de reler', async () => {
    await montar([trecho('a')], PALCO, { ...GANCHO, gancho_padrao: 'g2' });
    await tela.disparar(botao('Usar como gancho padrão do canal'), 'onClick');
    await pedido('PUT', 'padrao-do-canal').responder(200);
    expect(selo()).toBe('salvando…');
    await pedido('GET', 'padrao-do-canal').responder(200, { preset_id: 'g2' });
    await pedido('GET', '/gancho-padrao').responder(200, { ...GANCHO, gancho_padrao: 'g2' });
    await relerTrechos();
    expect(selo()).toBe('salvo');
  });
});

describe('o palco do preset que não chega ao corte', () => {
  const COM_PALCO = { ...PALCOS[1], payload: { palco: { nome: { visivel: true } } } };
  const falharAoLevar = async () => {
    await montar([trecho('a')]);
    qc.setQueryData(corteKey('c1'), { id: 'c1', projeto_id: 'live1' });
    qc.setQueryData(['layout-presets', 'palco_short'], [PALCOS[0], COM_PALCO]);
    await assentar();
    await tela.digitar(campo('palco_padrao'), 'p2');
    await pedido('PUT', 'palco-padrao').responder(200);
    expect(selo()).toBe('salvando…');
    await pedido('PUT', 'do-escopo').responder(500, { detail: 'banco ocupado' });
    await pedido('GET', 'palco-padrao').responder(200, { ...PALCO, palco_padrao: 'p2' });
    await relerTrechos();
  };
  const AVISO = 'não chegaram ao corte: banco ocupado';

  it('avisa por escrito, e trocar o gancho com sucesso não esconde', async () => {
    await falharAoLevar();
    expect(tela.texto()).toContain(AVISO);
    await tela.digitar(campo('gancho_padrao'), 'g2');
    await pedido('PUT', 'gancho-padrao').responder(200);
    await pedido('GET', 'gancho-padrao').responder(200, { ...GANCHO, gancho_padrao: 'g2' });
    await relerTrechos();
    expect(tela.texto()).toContain(AVISO);
    expect(selo()).toBe('não salvou');
  });

  it('levar de novo manda o mesmo palco, e aí sim está salvo', async () => {
    await falharAoLevar();
    await tela.disparar(tela.botao('levar de novo'), 'onClick');
    await pedido('PUT', 'do-escopo').responder(200);
    expect(tela.texto()).not.toContain(AVISO);
    expect(selo()).toBe('salvo');
  });

  const voltarDepoisDe = async (minutos: number) => {
    // Só os prazos são de mentira: o React desenha pelo `setImmediate`, que segue de verdade.
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    mostrar(false);
    for (let i = 0; i < 5; i += 1) await new Promise((pronto) => setImmediate(pronto));
    await vi.advanceTimersByTimeAsync(minutos * 60_000);
    vi.useRealTimers();
    mostrar(true);
    await assentar();
  };

  it('sair da tela e voltar bem depois ainda avisa', async () => {
    await falharAoLevar();
    await voltarDepoisDe(10);
    expect(tela.texto()).toContain(AVISO);
    expect(selo()).toBe('não salvou');
  });

  it('com outro palco escolhido, voltar bem depois não ressuscita o aviso do primeiro', async () => {
    await falharAoLevar();
    await tela.digitar(campo('palco_padrao'), 'p1');
    await pedido('PUT', 'palco-padrao').responder(200);
    await pedido('GET', 'palco-padrao').responder(200, PALCO);
    await relerTrechos();
    await voltarDepoisDe(10);
    expect(campo('palco_padrao').props.value).toBe('p1');
    expect(tela.texto()).not.toContain('levar de novo');
    expect(selo()).toBe('salvo');
  });

  it('apagado o preset, o corte fica sem palco e o aviso sai', async () => {
    await falharAoLevar();
    qc.setQueryData(['shorts', 'palco-padrao', 'c1'], { ...PALCO, palco_padrao: '', disponiveis: [PALCOS[0]] });
    await assentar();
    expect(tela.texto()).not.toContain('levar de novo');
  });

  it('escolher outro palco encerra o aviso do anterior', async () => {
    await falharAoLevar();
    await tela.digitar(campo('palco_padrao'), 'p1');
    await pedido('PUT', 'palco-padrao').responder(200);
    await pedido('GET', 'palco-padrao').responder(200, PALCO);
    await relerTrechos();
    expect(tela.texto()).not.toContain(AVISO);
    expect(selo()).toBe('salvo');
  });
});

describe('quem não segue', () => {
  it('um só fora, entre vários: o plural acompanha o total', async () => {
    await montar([trecho('a'), trecho('b', { legenda_y: 40 })]);
    expect(tela.texto()).toContain('1 de 2 trechos foge do padrão');
  });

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
