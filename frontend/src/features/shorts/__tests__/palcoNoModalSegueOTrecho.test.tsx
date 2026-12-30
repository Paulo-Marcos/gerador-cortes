import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, No } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { DefinirPalcoModal } from '../DefinirPalcoModal';
import { CORES_DA_LEGENDA } from '../LegendaPrevia';
import { PresetsDoPalco } from '../PresetsDoPalco';
import type { Retangulo, ShortSugerido } from '../shortsApi';
import { transcricaoDoCorteKey } from '../legendasDoCorte';
import { useEdicaoDoShort } from '../useEdicaoDoShort';
import { shortsDoCorteKey, usePalcoDoShort, usePalcoPadrao, useShortsDoCorte } from '../useShortsDoCorte';

// O modal do palco desenha o plano que vem do servidor, e o trecho muda antes dele. Aqui o
// servidor de mentira guarda o trecho, e o teste decide quando cada leitura do plano chega.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  globalThis.requestAnimationFrame = () => 0;
  const AMARELO = '#facc15';
  const estado = {
    AMARELO,
    /** O que cada gravação de preset levou. */
    presets: [] as unknown[],
    banco: {} as Record<string, unknown>,
    /** A janela de cada bloco num trecho sem ajuste. */
    doArranjo: {} as Record<string, unknown>,
    foraDoArranjo: [] as string[],
    planosPresos: null as null | (() => void)[],
    planoFalha: false,
    padraoFalha: false,
    gravacoes: [] as Record<string, unknown>[],
    leituras: [] as string[],
    legenda: null as unknown,
  };
  const PALCO = {
    canal_id: 'k1', estilo: 'atual', contorno_short: 32, fundo: 'grade', fundo_short: 'palco', estilo_da_legenda: 'contorno',
    cabecalho: { nome: 'Canal', handle: '@canal' }, placa: {}, cards: { ocultos: [] },
  };
  const plano = () => ({
    arranjo: 'pessoa_em_janela', arranjos: [], recortes: [], ajustados: [],
    regioes: { pessoa: { x: 600, y: 200, w: 600, h: 600 }, ...(estado.banco.recortes_palco as object) },
    slots: Object.fromEntries(
      Object.entries({ ...estado.doArranjo, ...(estado.banco.ajustes_palco as object) })
        .filter(([bloco]) => !estado.foraDoArranjo.includes(bloco)),
    ),
    legenda_cor: estado.banco.legenda_cor || AMARELO,
    legenda_fonte: estado.banco.legenda_fonte || 'Anton',
  });
  const json = (corpo: unknown, status = 200) => new Response(JSON.stringify(corpo), { status });
  globalThis.fetch = (async (pedido: Request) => {
    const caminho = new URL(pedido.url).pathname.replace('/api', '');
    if (pedido.method === 'PATCH' && caminho === '/shorts/s1') {
      const mudanca = JSON.parse(await pedido.text());
      estado.gravacoes.push(mudanca);
      Object.assign(estado.banco, mudanca);
      return json({});
    }
    if (pedido.method === 'DELETE') return new Response(null, { status: 204 });
    if (pedido.method !== 'GET') {
      const corpo = JSON.parse(await pedido.text());
      estado.presets.push(corpo.payload);
      return json({ id: 'p1', nome: 'Meu', tipo: 'palco_short', payload: corpo.payload ?? {} });
    }
    estado.leituras.push(caminho);
    if (caminho === '/shorts/corte/c1') return json({ shorts: [estado.banco] });
    if (caminho === '/shorts/corte/c1/palco-padrao') return estado.padraoFalha ? json({}, 500) : json({ palco_padrao: 'p1' });
    if (caminho === '/shorts/s1/palco') {
      if (estado.planoFalha) return json({ detail: 'sem banco' }, 500);
      const resposta = json(plano());
      if (!estado.planosPresos) return resposta;
      return new Promise<Response>((pronto) => estado.planosPresos?.push(() => pronto(resposta)));
    }
    // O palco do corte: guardar ou aplicar um preset espera por ele.
    if (caminho === '/channels') return json({ canais: [{ id: 'k1', ativo: true }] });
    if (caminho === '/cortes/c1') return json({ id: 'c1', projeto_id: 'live1' });
    if (caminho === '/channels/k1/palco/do-escopo') return json({ origem: 'canal', efetivo: PALCO });
    return new Promise<Response>(() => {});
  }) as typeof fetch;
  return estado;
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('../PalcoPrevia', () => ({ PalcoPrevia: ({ children }: { children: React.ReactNode }) => children }));
vi.mock('../EditorDePalco', () => ({ EditorDePalco: () => null, CamposDoPalco: () => null }));
vi.mock('../EditorDeRecorte', () => ({ EditorDeRecorte: () => null }));
vi.mock('../PalcoDoCorte', () => ({ PalcoDoCorte: () => null }));
vi.mock('../LegendaArrastavel', () => ({
  LegendaArrastavel: ({ aparencia }: { aparencia: unknown }) => {
    h.legenda = aparencia;
    return null;
  },
}));
vi.mock('@/features/channels/EstiloNoModal', () => ({ EstiloNoModal: () => null, FundosDoLimpo: () => null }));
vi.mock('@/features/channels/PalcoDoTipoNoModal', () => ({ PalcoDoTipoNoModal: () => null }));

// O espelho do vídeo pede um canvas, que o DOM de mentira não tem.
Object.assign(No.prototype, { getContext: () => null });

const INTEIRA = { x: 0, y: 352, w: 1080, h: 1080 };

function Mesa() {
  const short = useShortsDoCorte('c1').data?.shorts[0] as ShortSugerido;
  const edicao = useEdicaoDoShort('c1', [short]);
  const plano = usePalcoDoShort('s1', short.arranjo_palco);
  return (
    <>
      <button type="button" onClick={edicao.desfazer}>desfazer</button>
      <DefinirPalcoModal
        open onClose={() => undefined} short={short} corteId="c1" plano={plano.data ?? null} leitura={plano}
        fonte={{ largura: 1920, altura: 1080 }} video={{ current: null }} ocupado={edicao.ocupado}
        gravacaoFalhou={edicao.estado === 'falhou'} tempoAtualSeg={0}
        onAplicar={(mudanca) => edicao.gravar('s1', mudanca)}
      />
    </>
  );
}

/** O preset que o corte segue. */
const DO_CORTE = {
  arranjo: 'cheia', janela_cheia: 'pessoa', fundo: 'linho', legenda_cor: h.AMARELO, legenda_fonte: 'Anton', legenda_y: 60,
  recortes: { pessoa: { x: 1, y: 2, w: 300, h: 400 } }, ajustes: { pessoa: { ...INTEIRA, w: 900 } },
};

let tela: Tela;
const montar = async (oQue: React.ReactElement) => {
  tela = await montarDialogo(oQue, clienteSemRede((qc) => {
    qc.setQueryData(shortsDoCorteKey('c1'), { shorts: [{ ...h.banco }] });
    qc.setQueryData(['layout-presets', 'palco_short'], [{ id: 'p1', nome: 'Meu', tipo: 'palco_short', payload: DO_CORTE }]);
    qc.setQueryData(transcricaoDoCorteKey('c1'), { fonte: '', palavras: [] });
  }));
  await assentar();
};
const botao = (rotulo: string) =>
  tela.achar((n) => n.nodeName === 'BUTTON' && (n.props['aria-label'] === rotulo || n.textContent.trim() === rotulo))[0];
const clicar = async (rotulo: string) => {
  expect(botao(rotulo).props.disabled, `"${rotulo}" está travado`).toBeFalsy();
  await tela.disparar(botao(rotulo), 'onClick');
  await assentar();
};
const chegarOPlano = async () => {
  h.planosPresos?.splice(0).forEach((responder) => responder());
  await assentar();
};
const larguras = () => h.gravacoes.map((g) => (g.ajustes_palco as Record<string, Retangulo>)?.pessoa?.w);

beforeEach(() => {
  Object.assign(h, {
    banco: {
      id: 's1', numero: 1, titulo: 'Trecho', inicio_seg: 0, fim_seg: 30, duracao_seg: 30, segmentos: [],
      ajustes_palco: {}, recortes_palco: {}, palco_preset: '', moldura: 'palco', arranjo_palco: '',
      fundo_editorial: '', legenda_cor: '', legenda_fonte: '', legenda_x: 0, legenda_y: 0, legenda_largura: 0,
    },
    doArranjo: { pessoa: INTEIRA }, foraDoArranjo: [], presets: [],
    planosPresos: null, planoFalha: false, padraoFalha: false, gravacoes: [], leituras: [], legenda: null,
  });
});
afterEach(() => tela.limpar());

describe('o tamanho, com o plano novo a caminho', () => {
  it('depois do Ctrl+Z, o clique seguinte parte do tamanho a que se voltou', async () => {
    await montar(<Mesa />);
    await clicar('Diminuir o palco');
    await clicar('Diminuir o palco');
    h.planosPresos = [];
    await clicar('desfazer');
    await clicar('Diminuir o palco');
    expect(larguras()).toEqual([1029, 980, 1029, 980]);
  });

  it('sem saber o tamanho novo, os botões esperam o plano em vez de partir do antigo', async () => {
    await montar(<Mesa />);
    await clicar('Diminuir o palco');
    await clicar('Diminuir o palco');
    h.planosPresos = [];
    await clicar('voltar ao tamanho do arranjo');
    expect(botao('Diminuir o palco').props.disabled).toBe(true);
    expect(botao('Aumentar o palco').props.disabled).toBe(true);
    await chegarOPlano();
    await clicar('Diminuir o palco');
    expect(larguras()).toEqual([1029, 980, undefined, 1029]);
  });

  it('o ajuste guardado de uma janela que o arranjo não usa não entra na conta', async () => {
    h.banco.ajustes_palco = { pessoa: { ...INTEIRA, w: 600 }, tela: { x: 90, y: 0, w: 900, h: 500 } };
    h.foraDoArranjo = ['tela'];
    await montar(<Mesa />);
    h.planosPresos = [];
    await clicar('Fonte da legenda: Oswald — condensada clássica');
    expect(tela.texto()).toContain('56%');
    await clicar('Diminuir o palco');
    expect(Object.keys(h.gravacoes.at(-1)!.ajustes_palco as object)).toEqual(['pessoa']);
  });

  it('cliques seguidos não esperam: o trecho já sabe o próprio tamanho', async () => {
    await montar(<Mesa />);
    h.planosPresos = [];
    for (let i = 0; i < 3; i += 1) await clicar('Diminuir o palco');
    expect(larguras()).toEqual([1029, 980, 933]);
  });

  it.each([
    ['com o plano do último clique já na tela', true],
    ['com ele ainda a caminho', false],
  ])('o enquadramento segue a mesma regra, %s', async (_, chegou) => {
    await montar(<Mesa />);
    const lados = () => h.gravacoes.map((g) => (g.recortes_palco as Record<string, Retangulo>).pessoa?.w);
    await clicar('mais perto');
    if (!chegou) h.planosPresos = [];
    await clicar('mais perto');
    h.planosPresos ??= [];
    await clicar('desfazer');
    await clicar('mais perto');
    const [um, dois, voltou, denovo] = lados();
    expect([voltou, denovo]).toEqual([um, dois]);
    await clicar('desfazer');
    await clicar('desfazer');
    expect(botao('mais perto').props.disabled).toBe(true);
  });
});

describe('a legenda que o trecho herda do corte', () => {
  it('a prévia e os seletores mostram a cor e a fonte herdadas', async () => {
    await montar(<Mesa />);
    expect(h.legenda).toEqual({ cor: h.AMARELO, fonte: 'Anton' });
    const marcadas = CORES_DA_LEGENDA.filter((cor) => botao(`Cor da legenda: ${cor.nome}`).props['aria-pressed']);
    expect(marcadas.map((cor) => cor.hex)).toEqual([h.AMARELO]);
    expect(botao('Fonte da legenda: Anton — estreita e pesada').props['aria-pressed']).toBe(true);
    expect(botao('Fonte da legenda: Oswald — condensada clássica').props['aria-pressed']).toBe(false);
  });

  it('a do trecho vence, e aparece sem esperar o plano', async () => {
    await montar(<Mesa />);
    h.planosPresos = [];
    await clicar('Fonte da legenda: Oswald — condensada clássica');
    expect(h.legenda).toEqual({ cor: h.AMARELO, fonte: 'Oswald' });
    const [outra] = CORES_DA_LEGENDA.filter((cor) => cor.hex !== h.AMARELO);
    await clicar(`Cor da legenda: ${outra.nome}`);
    expect(h.legenda).toEqual({ cor: outra.hex, fonte: 'Oswald' });
  });
});

describe('no lugar da prévia que ainda não chegou', () => {
  it('diz que está montando, e não que falta marcar região', async () => {
    h.planosPresos = [];
    await montar(<Mesa />);
    expect(tela.texto()).toContain('Montando o palco…');
    expect(tela.texto()).not.toContain('Sem região marcada');
    await chegarOPlano();
    expect(tela.texto()).not.toContain('Montando o palco…');
  });

  it('diz que não conseguiu ler, quando a leitura falha', async () => {
    h.planoFalha = true;
    await montar(<Mesa />);
    expect(tela.texto()).toContain('Não consegui ler o palco deste trecho.');
  });
});

function Lista() {
  useShortsDoCorte('c1');
  usePalcoDoShort('s1', '');
  usePalcoPadrao('c1');
  return <PresetsDoPalco comoEstaHoje={() => ({}) as never} onAplicar={() => undefined} ocupado={false} />;
}

it.each(['Apagar Meu', 'regravar', 'Salvar'])('"%s" na lista de presets relê quem segue o preset', async (gesto) => {
  await montar(<Lista />);
  const [nome] = tela.achar((n) => n.nodeName === 'INPUT');
  await tela.disparar(nome, 'onChange', { target: { value: 'Novo' } });
  h.leituras = [];
  await clicar(gesto);
  expect(h.leituras).toEqual(
    expect.arrayContaining(['/shorts/corte/c1', '/shorts/s1/palco', '/shorts/corte/c1/palco-padrao']),
  );
});

it('regravar o preset a partir de um trecho que o segue não o esvazia', async () => {
  await montar(<Mesa />);
  await clicar('regravar');
  expect(h.presets).toEqual([expect.objectContaining(DO_CORTE)]);
});

const nomear = () =>
  tela.disparar(tela.achar((n) => n.props.placeholder === 'ex.: rosto cheio da live de terça')[0], 'onChange', { target: { value: 'Novo' } });

it.each(['regravar', 'Salvar'])('"%s" num trecho com preset de recortes próprio guarda as regiões da tela', async (gesto) => {
  h.banco.palco_preset = 'p9';
  await montar(<Mesa />);
  await nomear();
  await clicar(gesto);
  expect(h.presets).toEqual([expect.objectContaining({ recortes: { pessoa: { x: 600, y: 200, w: 600, h: 600 } } })]);
});

it('com as regiões ainda a caminho, guardar espera; aplicar, não', async () => {
  h.banco.palco_preset = 'p9';
  h.planosPresos = [];
  await montar(<Mesa />);
  await nomear();
  expect([botao('regravar').props.disabled, botao('Salvar').props.disabled]).toEqual([true, true]);
  expect(botao('aplicar').props.disabled).toBe(false);
  await chegarOPlano();
  expect([botao('regravar').props.disabled, botao('Salvar').props.disabled]).toEqual([false, false]);
});

it('sem conseguir ler o padrão do corte, não se guarda um preset vazio', async () => {
  h.padraoFalha = true;
  await montar(<Mesa />);
  await nomear();
  expect([botao('regravar').props.disabled, botao('Salvar').props.disabled]).toEqual([true, true]);
  expect(botao('Salvar').props.title).toContain('padrão do corte');
  expect(botao('aplicar').props.disabled).toBe(false);
});
