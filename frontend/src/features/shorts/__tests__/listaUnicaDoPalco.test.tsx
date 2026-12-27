import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { ReactNode } from 'react';
import { assentar, No } from '@/components/ui/__tests__/domDeElementos';
import { campo, clienteSemRede, marcar, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import type { PalcoShortPreset } from '@/types/presets';
import { corteKey } from '@/shared/chavesDeCache';
import { CAMPOS_DO_PALCO, mudancaDoPalco, palcoDoShort, SEGUIR_O_PALCO_PADRAO, temPalcoProprio } from '../aplicarPalco';
import { DefinirPalcoModal } from '../DefinirPalcoModal';
import { rotuloDaMudanca } from '../historicoDeEdicao';
import { transcricaoDoCorteKey } from '../legendasDoCorte';
import { PresetDoPalcoModal } from '../PresetDoPalcoModal';
import type { ShortSugerido } from '../shortsApi';

// Os campos do palco têm uma lista só, e o que se guarda, aplica e desfaz é o palco inteiro.

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  globalThis.requestAnimationFrame = () => 0;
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
vi.mock('../PalcoPrevia', () => ({ PalcoPrevia: ({ children }: { children: ReactNode }) => children }));
vi.mock('../EditorDePalco', () => ({ EditorDePalco: () => null, CamposDoPalco: () => null }));
vi.mock('../EditorDeRecorte', () => ({ EditorDeRecorte: () => null }));
vi.mock('../AmostrasDeFonte', () => ({ AmostrasDeFonte: () => null }));
vi.mock('../PalcoDoCorte', () => ({ PalcoDoCorte: () => <p>recortes do corte</p> }));
vi.mock('../LegendaArrastavel', () => ({ LegendaArrastavel: () => null }));
vi.mock('@/features/channels/EstiloNoModal', () => ({ EstiloNoModal: () => null, FundosDoLimpo: () => null }));
vi.mock('@/features/channels/PalcoDoTipoNoModal', () => ({ PalcoDoTipoNoModal: () => null }));
vi.mock('@/features/channels/usePalcoDoModal', () => ({
  usePalcoDoModal: () => ({
    rascunho: {}, efetivo: {}, componentes: null, estilo: 'atual', origem: 'canal', salvando: false, mudou: false,
    mudar: () => undefined, setEstilo: () => undefined, paraPreset: () => PALCO,
    dePreset: () => undefined, aplicar: () => undefined, herdar: () => undefined,
  }),
}));
Object.assign(No.prototype, { getContext: () => null });

const PALCO = { nome: { visivel: true } };
const RETANGULO = { x: 1, y: 2, w: 300, h: 400 };
const MEXIDO = { '': 'valor', '{}': { pessoa: RETANGULO }, '0': 55 } as const;
const valorDe = (vazio: unknown) => MEXIDO[(typeof vazio === 'object' ? '{}' : String(vazio)) as keyof typeof MEXIDO];
const COMPLETO = Object.fromEntries(CAMPOS_DO_PALCO.map((c) => [c.noPreset, valorDe(c.vazio)])) as unknown as PalcoShortPreset;
const intocado = {
  id: 's1', numero: 1, titulo: 'Trecho', inicio_seg: 0, fim_seg: 30, duracao_seg: 30, segmentos: [],
  palco_preset: '', palco_short_preset: '', moldura: 'palco',
  ...Object.fromEntries(CAMPOS_DO_PALCO.map((c) => [c.noTrecho, c.vazio])),
} as unknown as ShortSugerido;
const comTudo = { ...intocado, ...mudancaDoPalco('', COMPLETO) } as ShortSugerido;

describe('cada campo do palco', () => {
  it('o preset completo volta igual depois de aplicado num trecho', () => {
    expect(palcoDoShort(comTudo)).toEqual(COMPLETO);
  });

  it.each(CAMPOS_DO_PALCO.map((c) => [c.noTrecho, c] as const))('%s: marca o trecho, vai no preset e "seguir o padrão" o limpa', (_, c) => {
    const mexido = { ...intocado, [c.noTrecho]: valorDe(c.vazio) } as ShortSugerido;
    expect(temPalcoProprio(intocado)).toBe(false);
    expect(temPalcoProprio(mexido)).toBe(true);
    expect(palcoDoShort(mexido)[c.noPreset]).toEqual(valorDe(c.vazio));
    expect(temPalcoProprio({ ...mexido, ...SEGUIR_O_PALCO_PADRAO } as ShortSugerido)).toBe(false);
    expect(mudancaDoPalco('p1', {})[c.noTrecho]).toEqual(c.vazio);
  });
});

describe('o que o desfazer diz', () => {
  it.each([
    [{ legenda_x: 1, legenda_y: 2, legenda_largura: 3 }, 'a legenda'],
    [{ legenda_largura: 3 }, 'a legenda'],
    [{ legenda_cor: '#fff' }, 'a legenda'],
    [mudancaDoPalco('p1', COMPLETO), 'o palco'],
    [SEGUIR_O_PALCO_PADRAO, 'o palco'],
    [{ ajustes_palco: {} }, 'o palco'],
  ])('%j é "%s"', (mudanca, rotulo) => {
    expect(rotuloDaMudanca(mudanca)).toBe(rotulo);
  });
});

let tela: Tela;
beforeEach(() => {
  h.pedidos.length = 0;
});
afterEach(() => tela?.limpar());
const cliente = (padrao = 'p1') =>
  clienteSemRede((qc) => {
    qc.setQueryData(['layout-presets', 'palco_short'], [{ id: 'p1', nome: 'Meu', tipo: 'palco_short', payload: COMPLETO }]);
    qc.setQueryData(['shorts', 'palco-padrao', 'c1'], { palco_padrao: padrao });
    qc.setQueryData(transcricaoDoCorteKey('c1'), { palavras: [] });
    qc.setQueryData(corteKey('c1'), { id: 'c1', projeto_id: 'live1' });
  });
const clicar = async (rotulo: string) => {
  await tela.disparar(tela.botao(rotulo), 'onClick');
  await assentar();
};
const quadro = { fonte: { largura: 1920, altura: 1080 }, video: { current: null }, tempoAtualSeg: 0 };

describe('os botões de preset no palco do trecho', () => {
  const aplicar = vi.fn();
  const abrir = async (short: ShortSugerido) => {
    aplicar.mockReset();
    tela = await montarDialogo(
      <DefinirPalcoModal open onClose={() => undefined} short={short} corteId="c1" plano={null} ocupado={false} onAplicar={aplicar} {...quadro} />,
      cliente(''),
    );
  };

  it('"aplicar" grava no trecho o preset inteiro, com a marca de onde veio', async () => {
    await abrir(intocado);
    await clicar('aplicar');
    expect(aplicar).toHaveBeenCalledWith(mudancaDoPalco('p1', COMPLETO));
  });

  it.each([['regravar', 'PUT'], ['Salvar', 'POST']])('"%s" guarda o palco inteiro que o trecho decidiu', async (rotulo, metodo) => {
    await abrir(comTudo);
    const nome = tela.achar((n) => n.props.placeholder === 'ex.: rosto cheio da live de terça')[0];
    await tela.disparar(nome, 'onChange', { target: { value: 'Novo' } });
    await clicar(rotulo);
    const [gravado] = h.pedidos.filter((p) => p.metodo === metodo && p.url.includes('/presets/layout'));
    expect(gravado.corpo.payload).toMatchObject({ ...COMPLETO, estilo: 'atual', palco: PALCO });
  });
});

describe('o editor do preset', () => {
  const abrir = async (padrao: string) => {
    tela = await montarDialogo(
      <PresetDoPalcoModal onClose={() => undefined} corteId="c1" presetId="p1" base={intocado} {...quadro} />,
      cliente(padrao),
    );
  };
  const noCorte = () => h.pedidos.filter((p) => p.corpo.escopo === 'corte');

  it('não mostra o que mexe no corte, nem fala em "este trecho"', async () => {
    await abrir('p1');
    expect(tela.texto()).not.toContain('recortes do corte');
    expect(tela.texto()).not.toContain('Este trecho');
    expect(tela.texto()).not.toContain('voltar ao lugar do palco');
    expect(tela.texto()).toContain('Este preset já tem lugar próprio.');
  });

  it.each([
    ['o corte já o segue', 'p1', 1],
    ['o corte segue outro', 'p2', 0],
  ])('sem marcar "usar como padrão", %s: o palco dele vai ao corte %s → %i vez', async (_, padrao, vezes) => {
    await abrir(padrao);
    await marcar(tela, 'virar_padrao', false);
    expect(campo(tela, 'virar_padrao').props.checked).toBe(false);
    await clicar('Salvar alterações');
    expect(noCorte()).toHaveLength(vezes);
  });
});
