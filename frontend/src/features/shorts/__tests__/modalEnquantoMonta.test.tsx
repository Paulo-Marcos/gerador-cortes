import { act, useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, No } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { DefinirPalcoModal } from '../DefinirPalcoModal';
import { transcricaoDoCorteKey } from '../legendasDoCorte';
import type { LugarDaLegenda } from '../previaLegenda';
import type { PlanoDesenhavel, ShortSugerido } from '../shortsApi';

// O modal segue mostrando a prévia anterior enquanto o palco novo é montado. Ela é só desenho:
// nada do que se grava nessa hora pode sair errado, e ela nunca é a de outro trecho.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  globalThis.requestAnimationFrame = () => 0;
  const estado = {
    simulado: null as unknown,
    lugar: null as unknown,
    editor: null as null | { ativo: boolean; onArrastando: (a: object) => void },
    presetsGravados: 0,
  };
  globalThis.fetch = (async (pedido: Request) => {
    if (pedido.url.includes('/palco/simular')) return new Response(JSON.stringify(estado.simulado), { status: 200 });
    if (pedido.url.includes('/presets/layout') && pedido.method !== 'GET') estado.presetsGravados += 1;
    return new Promise<Response>(() => {});
  }) as typeof fetch;
  return estado;
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('../PalcoPrevia', () => ({
  PalcoPrevia: ({ plano, children }: { plano: { nome: string }; children: React.ReactNode }) => (
    <div>{`prévia ${plano.nome}`}{children}</div>
  ),
}));
vi.mock('../EditorDePalco', () => ({
  EditorDePalco: (props: NonNullable<typeof h.editor>) => { h.editor = props; return null; },
  CamposDoPalco: () => null,
}));
vi.mock('../EditorDeRecorte', () => ({ EditorDeRecorte: () => null }));
vi.mock('../PalcoDoCorte', () => ({ PalcoDoCorte: () => null }));
vi.mock('../LegendaArrastavel', () => ({
  LegendaArrastavel: ({ lugar }: { lugar: LugarDaLegenda }) => { h.lugar = lugar; return null; },
}));
vi.mock('@/features/channels/EstiloNoModal', () => ({ EstiloNoModal: () => null, FundosDoLimpo: () => null }));
vi.mock('@/features/channels/PalcoDoTipoNoModal', () => ({ PalcoDoTipoNoModal: () => null }));
// O espelho do vídeo pede um canvas, que o DOM de mentira não tem.
Object.assign(No.prototype, { getContext: () => null });

const PESSOA = { x: 0, y: 0, w: 320, h: 360 };
const plano = (nome: string, mais: object = {}) =>
  ({
    nome, arranjo: 'cheia', arranjos: [], ajustados: [], regioes: { pessoa: PESSOA }, recortes: [{ regiao: 'pessoa' }],
    slots: { pessoa: { x: 0, y: 352, w: 1080, h: 1080 } }, legenda_x: 50, legenda_y: 50, legenda_largura: 50, ...mais,
  }) as unknown as PlanoDesenhavel;
const trecho = (id: string) =>
  ({
    id, numero: 1, titulo: id, inicio_seg: 0, fim_seg: 30, segmentos: [], ajustes_palco: {}, recortes_palco: {},
    palco_preset: '', arranjo_palco: '', legenda_x: 0, legenda_y: 0, legenda_largura: 0,
  }) as unknown as ShortSugerido;

interface Estado { short: ShortSugerido; plano: PlanoDesenhavel | null; falhou?: boolean }
const releu = vi.fn();
let trocar: (estado: Estado) => void;
function Mesa({ inicial }: { inicial: Estado }) {
  const [estado, setEstado] = useState(inicial);
  trocar = setEstado;
  return (
    <DefinirPalcoModal
      open onClose={vi.fn()} short={estado.short} corteId="c1" plano={estado.plano}
      leitura={{ isFetching: !estado.plano && !estado.falhou, isError: Boolean(estado.falhou), refetch: releu }}
      fonte={{ largura: 1920, altura: 1080 }} video={{ current: null }} ocupado={false} tempoAtualSeg={0} onAplicar={vi.fn()}
    />
  );
}

let tela: Tela;
const S1 = trecho('s1');
const abrir = async (oPlano: PlanoDesenhavel) => {
  tela = await montarDialogo(<Mesa inicial={{ short: S1, plano: oPlano }} />, clienteSemRede((qc) => {
    qc.setQueryData(transcricaoDoCorteKey('c1'), { fonte: '', palavras: [] });
    qc.setQueryData(['shorts', 'palco-padrao', 'c1'], { palco_padrao: '', disponiveis: [] });
    qc.setQueryData(['layout-presets', 'palco_short'], [{ id: 'p1', nome: 'Meu', tipo: 'palco_short', payload: { recortes: { pessoa: PESSOA } } }]);
  }));
  await assentar();
};
const mudar = async (estado: Estado) => {
  await act(async () => trocar(estado));
  await assentar();
};

const confirmar = vi.fn();
beforeEach(() => {
  Object.assign(h, { simulado: null, lugar: null, editor: null, presetsGravados: 0 });
  releu.mockReset();
  confirmar.mockReset().mockReturnValue(false);
  vi.stubGlobal('confirm', confirmar);
});
afterEach(async () => {
  await tela.limpar();
  vi.unstubAllGlobals();
});

describe('com o palco novo a caminho', () => {
  it('a prévia do trecho fica, e diz que o novo está sendo montado', async () => {
    await abrir(plano('do s1'));
    await mudar({ short: S1, plano: null });
    expect(tela.texto()).toContain('prévia do s1');
    expect(tela.texto()).toContain('montando o palco novo…');
  });

  it('a legenda fica no lugar que herdou: arrastá-la grava a partir dali', async () => {
    await abrir(plano('do s1'));
    const antes = h.lugar;
    expect(antes).toMatchObject({ y: 50, largura: 50 });
    await mudar({ short: S1, plano: null });
    expect(h.lugar).toEqual(antes);
  });

  it('as janelas não se arrastam: partiriam do arranjo anterior', async () => {
    await abrir(plano('do s1'));
    await tela.disparar(tela.botao('mover no quadro'), 'onClick');
    expect(h.editor?.ativo).toBe(true);
    await mudar({ short: S1, plano: null });
    expect(h.editor?.ativo).toBe(false);
  });

  it('o arraste de um trecho não aparece no outro', async () => {
    await abrir(plano('do s1'));
    h.simulado = plano('arrastada no s1');
    await act(async () => h.editor?.onArrastando({ pessoa: PESSOA }));
    await assentar();
    expect(tela.texto()).toContain('prévia arrastada no s1');
    await mudar({ short: trecho('s2'), plano: null });
    expect(tela.texto()).not.toMatch(/prévia (arrastada|do s1)/);
    expect(tela.texto()).toContain('Montando o palco…');
  });

  it('a leitura que falha deixa tentar de novo', async () => {
    await abrir(plano('do s1'));
    await mudar({ short: S1, plano: null, falhou: true });
    expect(tela.texto()).toContain('Não consegui ler o palco deste trecho.');
    await tela.disparar(tela.botao('Tentar de novo'), 'onClick');
    expect(releu).toHaveBeenCalledOnce();
  });
});

it('regravar um preset com janelas, a partir de um trecho sem nenhuma, pergunta antes', async () => {
  await abrir(plano('do s1', { regioes: {}, recortes: [], slots: {} }));
  await tela.disparar(tela.botao('regravar'), 'onClick');
  expect(confirmar.mock.calls[0]?.[0]).toContain('apaga as janelas dele');
  expect(h.presetsGravados).toBe(0);
});
