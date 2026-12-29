import type { QueryClient } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { campo, clienteSemRede, montarDialogo, provarDescarte, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import type { PalcoShortPreset } from '@/types/presets';
import { mudancaDoPalco, palcoDoShort, SEGUIR_O_PALCO_PADRAO, temPalcoProprio } from '../aplicarPalco';
import { PresetDoPalcoModal } from '../PresetDoPalcoModal';
import type { ShortSugerido } from '../shortsApi';
import { transcricaoDoCorteKey } from '../legendasDoCorte';

// O lugar da legenda é parte do preset de palco. O operador arrastava a legenda no editor,
// salvava, e o preset saía sem o lugar: o backend o guarda, a tela é que não o mandava.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const pedidos: { metodo: string; url: string; corpo: Record<string, unknown> }[] = [];
  globalThis.fetch = (async (pedido: Request) => {
    if (pedido.method === 'GET') return new Promise<Response>(() => {});
    const corpo = JSON.parse((await pedido.text()) || '{}');
    pedidos.push({ metodo: pedido.method, url: pedido.url, corpo });
    return new Response(JSON.stringify({ id: 'p1', slots: {}, ...corpo }), { status: 200 });
  }) as typeof fetch;
  return { pedidos };
});

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('../PalcoPrevia', () => ({ PalcoPrevia: ({ children }: { children: ReactNode }) => <div>{children}</div> }));
vi.mock('../EditorDePalco', () => ({ EditorDePalco: () => null, CamposDoPalco: () => null }));
vi.mock('../AmostrasDeFonte', () => ({ AmostrasDeFonte: () => null }));
vi.mock('../PalcoDoCorte', () => ({ PalcoDoCorte: () => null }));
// Sem medidas no node: o botão solta a legenda onde o operador a teria deixado.
vi.mock('../LegendaPrevia', async (original) => ({
  ...(await original<typeof import('../LegendaPrevia')>()),
  LegendaDoCanal: (props: { lugar: Lugar; onSoltar: (lugar: Lugar) => void }) => (
    <button name="legenda" data-lugar={JSON.stringify(props.lugar)} onClick={() => props.onSoltar({ x: 40, y: 55, largura: 72 })}>
      arrastar a legenda
    </button>
  ),
}));
vi.mock('@/features/channels/EstiloNoModal', () => ({ EstiloNoModal: () => null, FundosDoLimpo: () => null }));
vi.mock('@/features/channels/PalcoDoTipoNoModal', () => ({ PalcoDoTipoNoModal: () => null }));
vi.mock('@/features/channels/usePalcoDoModal', () => ({
  usePalcoDoModal: () => ({
    rascunho: {}, efetivo: {}, componentes: null, estilo: 'atual', origem: 'canal', salvando: false, mudou: false,
    mudar: () => undefined, setEstilo: () => undefined, paraPreset: () => undefined,
    dePreset: () => undefined, aplicar: () => undefined, herdar: () => undefined,
  }),
}));

type Lugar = { x: number; y: number; largura: number };

const trecho = {
  id: 's1', numero: 1, titulo: 'Trecho', inicio_seg: 0, fim_seg: 30, duracao_seg: 30, segmentos: [],
  arranjo_palco: '', janela_cheia: '', ajustes_palco: {}, recortes_palco: {}, fundo_editorial: '',
  legenda_cor: '', legenda_fonte: '', legenda_x: 0, legenda_y: 0, legenda_largura: 0,
  palco_preset: '', palco_short_preset: '', moldura: 'palco',
} as unknown as ShortSugerido;

const ANTIGO = { arranjo: 'cheia' };
const COM_LUGAR = { arranjo: 'cheia', legenda_x: 30, legenda_y: 60, legenda_largura: 80 };

const semear = (payload: Partial<PalcoShortPreset>) => (qc: QueryClient) => {
  qc.setQueryData(['layout-presets', 'palco_short'], [{ id: 'p1', nome: 'Rosto cheio', tipo: 'palco_short', payload }]);
  qc.setQueryData(['shorts', 'palco-padrao', 'c1'], { palco_padrao: 'p1' });
  qc.setQueryData(transcricaoDoCorteKey('c1'), { palavras: [] });
};
const editor = (fechar = () => undefined as void, base = trecho) => (
  <PresetDoPalcoModal
    onClose={fechar} corteId="c1" presetId="p1" base={base}
    fonte={{ largura: 1920, altura: 1080 }} video={{ current: null }} tempoAtualSeg={0}
  />
);
const lugarNaPrevia = (tela: Tela) => JSON.parse(String(campo(tela, 'legenda').props['data-lugar']));
const ultimo = (metodo: string, parte: string) =>
  h.pedidos.filter((p) => p.metodo === metodo && p.url.includes(parte)).at(-1)?.corpo as { payload: PalcoShortPreset; palco: Record<string, unknown> };

describe('o editor de preset dos padrões do corte', () => {
  let tela: Tela;
  beforeEach(() => {
    h.pedidos.length = 0;
  });
  afterEach(() => tela.limpar());
  const abrir = async (payload: Partial<PalcoShortPreset>, base = trecho) => {
    tela = await montarDialogo(editor(undefined, base), clienteSemRede(semear(payload)));
  };
  const clicar = async (rotulo: string) => {
    await tela.disparar(tela.botao(rotulo), 'onClick');
    await assentar();
  };

  it('arrastar a legenda e salvar guarda o lugar, e reabrir a mostra lá', async () => {
    await abrir(ANTIGO);
    await clicar('arrastar a legenda');
    await clicar('Salvar alterações');
    const { payload } = ultimo('PUT', '/presets/layout/p1');
    expect(payload).toMatchObject({ legenda_x: 40, legenda_y: 55, legenda_largura: 72 });

    await tela.limpar();
    await abrir(payload);
    expect(lugarNaPrevia(tela)).toEqual({ x: 40, y: 55, largura: 72 });
  });

  it('a prévia é simulada com o lugar do rascunho', async () => {
    await abrir(ANTIGO);
    await clicar('arrastar a legenda');
    expect(ultimo('POST', '/palco/simular').palco).toMatchObject({ legenda_x: 40, legenda_y: 55, legenda_largura: 72 });
  });

  it('mudar só a largura guarda a largura e deixa o resto herdando', async () => {
    await abrir(ANTIGO);
    const [estreitar] = tela.achar((n) => n.props['aria-label'] === 'Estreitar a legenda');
    await tela.disparar(estreitar, 'onClick');
    await clicar('Salvar alterações');
    const { payload } = ultimo('PUT', '/presets/layout/p1');
    expect(payload.legenda_largura).toBeGreaterThan(0);
    expect([payload.legenda_x, payload.legenda_y]).toEqual([0, 0]);
  });

  it('preset antigo salvo sem mexer na legenda continua sem decidir o lugar', async () => {
    // O trecho que empresta o quadro tem lugar próprio: ele não pode vazar para o preset.
    await abrir(ANTIGO, { ...trecho, legenda_x: 20, legenda_y: 30, legenda_largura: 50 });
    await clicar('Salvar alterações');
    const { payload } = ultimo('PUT', '/presets/layout/p1');
    expect([payload.legenda_x, payload.legenda_y, payload.legenda_largura]).toEqual([0, 0, 0]);
  });
});

provarDescarte('preset do palco (só a legenda movida)', {
  dialogo: (fechar) => editor(fechar),
  semear: semear(COM_LUGAR),
  mexer: (t) => t.disparar(t.botao('arrastar a legenda'), 'onClick'),
  valor: lugarNaPrevia,
  mexido: { x: 40, y: 55, largura: 72 },
});

describe('o lugar da legenda vai e volta entre o trecho e o preset', () => {
  const NO_TRECHO = { legenda_x: 30, legenda_y: 60, legenda_largura: 80 };

  it('guardar o palco do trecho como preset leva o lugar', () => {
    expect(palcoDoShort({ ...trecho, ...NO_TRECHO })).toMatchObject(NO_TRECHO);
  });

  it('aplicar o preset põe a legenda no lugar dele', () => {
    expect(mudancaDoPalco('p1', COM_LUGAR)).toMatchObject(NO_TRECHO);
  });

  it('aplicar um preset sem lugar devolve a legenda à herança, sem guardar a do trecho anterior', () => {
    expect(mudancaDoPalco('p1', ANTIGO)).toMatchObject({ legenda_x: 0, legenda_y: 0, legenda_largura: 0 });
  });

  it.each(['legenda_x', 'legenda_y', 'legenda_largura'])('%s conta como palco próprio, e "seguir o padrão" o limpa', (nome) => {
    const mexido = { ...trecho, [nome]: 50 };
    expect(temPalcoProprio(trecho)).toBe(false);
    expect(temPalcoProprio(mexido)).toBe(true);
    expect(temPalcoProprio({ ...mexido, ...SEGUIR_O_PALCO_PADRAO } as ShortSugerido)).toBe(false);
  });
});
