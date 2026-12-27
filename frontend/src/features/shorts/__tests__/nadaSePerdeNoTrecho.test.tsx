import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { useLayoutPresets, useUpdateLayoutPreset } from '@/shared/palco/useLayoutPresets';
import { GanchoPadraoDoCorte } from '../GanchoPadraoDoCorte';
import { LegendaPrevia } from '../LegendaPrevia';
import { PalcoPadraoDoCorte } from '../PalcoPadraoDoCorte';
import type { ShortSugerido } from '../shortsApi';
import { useEdicaoDoShort } from '../useEdicaoDoShort';
import { ganchoPadraoKey, shortsDoCorteKey, useShortsDoCorte } from '../useShortsDoCorte';

// O que o operador mexe no palco, na legenda e nos padrões do corte aparece na hora e fica.
// A rede é de mentira: cada gravação espera a resposta que o teste der.

type Corpo = Record<string, unknown>;
const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = {
    /** O que as leituras respondem; sem isto, ficam sem resposta. */
    ler: null as null | (() => Promise<object>),
    pedidos: [] as { url: string; corpo: Corpo; responder: (status: number, corpo?: object) => void }[],
  };
  globalThis.fetch = (async (pedido: Request) => {
    if (pedido.method === 'GET') {
      if (!estado.ler) return new Promise<Response>(() => {});
      return new Response(JSON.stringify(await estado.ler()), { status: 200 });
    }
    const texto = await pedido.text();
    return new Promise<Response>((pronto) => {
      estado.pedidos.push({
        url: pedido.url,
        corpo: texto ? JSON.parse(texto) : {},
        responder: (status, corpo = {}) => pronto(new Response(JSON.stringify(corpo), { status })),
      });
    });
  }) as typeof fetch;
  return estado;
});

const corpos = () => h.pedidos.map((pedido) => pedido.corpo);
const responder = async (indice: number, status = 200, corpo?: object) => {
  h.pedidos[indice].responder(status, corpo);
  await assentar();
};

let tela: Tela;
beforeEach(() => {
  h.pedidos = [];
  h.ler = null;
});
afterEach(async () => {
  await tela?.limpar();
});
const clicar = (rotulo: string) => tela.disparar(tela.botao(rotulo), 'onClick');

describe('gestos seguidos no mesmo trecho', () => {
  const SHORT = { id: 's1', legenda_y: 80, ajustes_palco: {}, inicio_seg: 0, fim_seg: 9 };
  /** A tela em miniatura: lê o trecho da lista e grava pelo caminho único de escrita. */
  function Mesa() {
    const lista = useShortsDoCorte('c1');
    const short = lista.data?.shorts[0] as ShortSugerido;
    const edicao = useEdicaoDoShort('c1', [short]);
    const mover = (bloco: string) =>
      edicao.gravar('s1', { ajustes_palco: { ...short.ajustes_palco, [bloco]: { x: 1, y: 2, w: 3, h: 4 } } });
    return (
      <>
        <button type="button" onClick={() => mover('pessoa')}>mover pessoa</button>
        <button type="button" onClick={() => mover('conteudo')}>mover tela</button>
        <button type="button" onClick={() => edicao.gravar('s1', { legenda_y: (short.legenda_y ?? 0) - 30 })}>subir</button>
        <button type="button" onClick={() => void lista.refetch()}>reler</button>
        <button type="button" onClick={edicao.desfazer}>desfazer</button>
        <button type="button" onClick={edicao.confirmarSalvo}>ctrl s</button>
        <output>{`blocos=${Object.keys(short.ajustes_palco ?? {}).join('+')} y=${short.legenda_y} selo=${edicao.estado} erro=${edicao.erro}`}</output>
      </>
    );
  }
  beforeEach(async () => {
    tela = await montarDialogo(
      <Mesa />,
      clienteSemRede((qc) => qc.setQueryData(shortsDoCorteKey('c1'), { shorts: [SHORT] })),
    );
  });

  it('mover um bloco e logo o outro grava os dois', async () => {
    await clicar('mover pessoa');
    await clicar('mover tela');
    expect(tela.texto()).toContain('blocos=pessoa+conteudo');
    await responder(0);
    expect(Object.keys(corpos()[1].ajustes_palco as object)).toEqual(['pessoa', 'conteudo']);
  });

  it('dois passos na legenda somam, e cada Ctrl+Z desfaz um', async () => {
    await clicar('subir');
    await clicar('subir');
    expect(tela.texto()).toContain('y=20');
    await clicar('desfazer');
    expect(tela.texto()).toContain('y=50');
    await clicar('desfazer');
    expect(tela.texto()).toContain('y=80');
    for (const i of [0, 1, 2, 3]) await responder(i);
    expect(corpos().map((corpo) => corpo.legenda_y)).toEqual([50, 20, 50, 80]);
  });

  it('uma gravação espera a anterior: a mais velha não chega por último', async () => {
    await clicar('subir');
    await clicar('subir');
    expect(h.pedidos).toHaveLength(1);
    await responder(0);
    expect(h.pedidos).toHaveLength(2);
  });

  it('a que falha devolve o valor à tela, e o "salvo" da seguinte não a esconde', async () => {
    await clicar('subir');
    await clicar('mover pessoa');
    await responder(0, 500, { detail: 'disco cheio' });
    expect(tela.texto()).toContain('blocos=pessoa y=80');
    await responder(1);
    expect(tela.texto()).toContain('selo=falhou erro=disco cheio');
    await clicar('ctrl s');
    expect(tela.texto()).toContain('selo=falhou');

    await clicar('subir');
    await responder(2);
    expect(tela.texto()).toContain('y=50 selo=gravado erro=');
    expect(tela.texto()).not.toContain('disco cheio');
  });

  it('com gestos na fila, ninguém relê: o servidor ainda não tem todos', async () => {
    const ler = vi.fn(async () => ({ shorts: [{ ...SHORT, legenda_y: 50 }] }));
    h.ler = ler;
    await clicar('subir');
    await clicar('subir');
    await responder(0);
    expect(ler).not.toHaveBeenCalled();
    expect(tela.texto()).toContain('y=20');
    ler.mockResolvedValue({ shorts: [{ ...SHORT, legenda_y: 20 }] });
    await responder(1);
    expect(ler).toHaveBeenCalled();
    expect(tela.texto()).toContain('y=20');
  });

  it('a releitura que já estava a caminho não apaga o gesto', async () => {
    let chegar = (_: object) => {};
    h.ler = () => new Promise((pronto) => (chegar = pronto));
    await clicar('reler');
    await clicar('subir');
    chegar({ shorts: [SHORT] });
    await assentar();
    expect(tela.texto()).toContain('y=50');
  });

  it('a falha não derruba o gesto que veio depois dela no mesmo campo', async () => {
    await clicar('subir');
    await clicar('subir');
    await responder(0, 500);
    expect(tela.texto()).toContain('y=20');
  });
});

describe('a legenda arrastada', () => {
  const ouvintes = new Map<string, (evento: object) => void>();
  const soltou = vi.fn();
  beforeEach(async () => {
    soltou.mockReset();
    vi.stubGlobal('addEventListener', (nome: string, f: () => void) => ouvintes.set(nome, f));
    vi.stubGlobal('removeEventListener', (nome: string) => ouvintes.delete(nome));
    tela = await montarDialogo(
      <LegendaPrevia palavras={[]} inicioSeg={0} fimSeg={9} tempoAtualSeg={1} lugar={{ x: 50, y: 60, largura: 80 }} onMover={vi.fn()} onSoltar={soltou} />,
    );
    const quadro = tela.achar((no) => no.props['aria-hidden'] === true)[0];
    Object.assign(quadro, { getBoundingClientRect: () => ({ width: 200, height: 400 }) });
    const caixa = tela.achar((no) => 'onPointerDown' in no.props && Boolean(no.props.onPointerDown))[0];
    await tela.disparar(caixa, 'onPointerDown', { clientX: 10, clientY: 10, currentTarget: { setPointerCapture() {} } });
  });
  afterEach(() => vi.unstubAllGlobals());

  it.each([0, 2])('clicar, tremendo %i px, não grava nada: o trecho segue o padrão do corte', (tremor) => {
    ouvintes.get('pointermove')?.({ clientX: 10, clientY: 10 + tremor });
    ouvintes.get('pointerup')?.({});
    expect(soltou).not.toHaveBeenCalled();
    expect(ouvintes.has('pointermove')).toBe(false);
  });

  it('arrastar grava o lugar onde soltou', () => {
    ouvintes.get('pointermove')?.({ clientX: 10, clientY: -30 });
    ouvintes.get('pointerup')?.({});
    expect(soltou).toHaveBeenCalledExactlyOnceWith({ x: 50, y: 50, largura: 80 });
  });
});

describe('o preset recém-salvo', () => {
  it('já está na lista quando o editor reabre, sem esperar a releitura', async () => {
    const velho = { id: 'p1', nome: 'Velho', tipo: 'palco_short', payload: {} };
    function Presets() {
      const lista = useLayoutPresets({ tipo: 'palco_short' }).data ?? [];
      const salvar = useUpdateLayoutPreset();
      return (
        <>
          <button type="button" onClick={() => salvar.mutate({ id: 'p1', body: { nome: 'Novo' } })}>salvar</button>
          <output>{lista.map((preset) => preset.nome).join()}</output>
        </>
      );
    }
    tela = await montarDialogo(
      <Presets />,
      clienteSemRede((qc) => qc.setQueryData(['layout-presets', 'palco_short'], [velho])),
    );
    await clicar('salvar');
    await responder(0, 200, { ...velho, nome: 'Novo' });
    expect(tela.texto()).toContain('Novo');
  });
});

describe('trocar o padrão do corte e falhar', () => {
  const PADRAO = { palco_padrao: 'x1', gancho_padrao: 'x1', nome: '', payload: {}, customizados: 1, disponiveis: [{ id: 'x1', nome: 'Um' }, { id: 'x2', nome: 'Dois' }] };
  const AVISO = 'Não salvou: banco ocupado';
  it.each([
    ['palco', 'palco_padrao', <PalcoPadraoDoCorte key="p" corteId="c1" podeEditar onEditar={vi.fn()} />],
    ['gancho', 'gancho_padrao', <GanchoPadraoDoCorte key="g" corteId="c1" onEditar={vi.fn()} />],
  ])('%s: a tela diz que não salvou, e se cala quando a gravação seguinte dá certo', async (_, nome, componente) => {
    tela = await montarDialogo(
      componente,
      clienteSemRede((qc) => {
        qc.setQueryData(['shorts', 'palco-padrao', 'c1'], PADRAO);
        qc.setQueryData(ganchoPadraoKey('c1'), PADRAO);
      }),
    );
    const select = tela.achar((no) => no.props.name === nome)[0];
    await tela.digitar(select, 'x2');
    expect(tela.texto()).not.toContain(AVISO);
    await responder(0, 500, { detail: 'banco ocupado' });
    expect(tela.texto()).toContain(AVISO);

    vi.stubGlobal('confirm', () => true);
    await clicar('fazer todos seguirem');
    await responder(1);
    vi.unstubAllGlobals();
    expect(tela.texto()).not.toContain(AVISO);
  });
});
