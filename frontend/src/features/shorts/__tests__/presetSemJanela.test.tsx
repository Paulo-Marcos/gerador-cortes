import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { campo, clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import type { PalcoShortPreset } from '@/types/presets';
import { confirmarSemJanela } from '../janelasDoPalco';
import { PresetDoPalcoModal } from '../PresetDoPalcoModal';
import { PresetsDoPalco } from '../PresetsDoPalco';
import type { ShortSugerido } from '../shortsApi';

// Um preset de palco só com a legenda não monta palco: os trechos que o seguem saem no recorte
// 9:16 e a prévia some. Ele nascia assim, e regravar esvaziava o que tinha janela, sem aviso.

const PESSOA = { x: 0, y: 0, w: 320, h: 360 };

const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  const estado = { gravados: [] as Record<string, unknown>[], plano: {} as object, simulados: [] as Record<string, unknown>[], preso: false };
  globalThis.fetch = (async (pedido: Request) => {
    const json = (corpo: unknown) => new Response(JSON.stringify(corpo), { status: 200 });
    if (pedido.url.includes('/palco/simular')) {
      estado.simulados.push(JSON.parse(await pedido.text()));
      if (estado.preso) return new Promise<Response>(() => {});
      return json(estado.plano);
    }
    if (pedido.url.includes('/presets/layout') && pedido.method !== 'GET') {
      estado.gravados.push(JSON.parse(await pedido.text()));
      return json({ id: 'novo' });
    }
    return new Promise<Response>(() => {});
  }) as typeof fetch;
  return estado;
});

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('../DefinirPalcoModal', () => ({
  DefinirPalcoModal: ({ rascunho, onAplicar }: { rascunho: { rodape: React.ReactNode }; onAplicar: (m: object) => void }) => (
    <div>
      <button type="button" onClick={() => onAplicar({ recortes_palco: {} })}>tirar janelas</button>
      {rascunho.rodape}
    </div>
  ),
}));

const confirmar = vi.fn();
let tela: Tela;
beforeEach(() => {
  Object.assign(h, { gravados: [], simulados: [], preso: false, plano: { regioes: {}, recortes: [] } });
  confirmar.mockReset().mockReturnValue(false);
  vi.stubGlobal('confirm', confirmar);
});
afterEach(async () => {
  await tela?.limpar();
  vi.unstubAllGlobals();
});

const recortesGravados = () => h.gravados.map((g) => (g.payload as PalcoShortPreset).recortes);

describe('quando avisar', () => {
  it.each([
    ['com janela na foto, nunca', { recortes: { pessoa: PESSOA } }, { plano: { recortes: [] } }, 0],
    ['sem janela em lugar nenhum', { recortes: {} }, { plano: { recortes: [] } }, 1],
    ['sem janela, com as do corte marcadas, não: o palco monta', { recortes: {} }, { plano: { recortes: [{}] } }, 0],
    ['sem janela e sem o plano, não: não se sabe se monta', { recortes: {} }, { plano: undefined }, 0],
    ['a regravação que apagaria as do preset, mesmo assim', { recortes: {} }, { plano: { recortes: [{}] }, anterior: { recortes: { pessoa: PESSOA } } }, 1],
  ])('%s', (_, foto, contexto, vezes) => {
    expect(confirmarSemJanela(foto, contexto)).toBe(vezes === 0);
    expect(confirmar).toHaveBeenCalledTimes(vezes);
  });
});

describe('na lista de presets do trecho', () => {
  const abrir = async (doPreset: object) => {
    tela = await montarDialogo(
      <PresetsDoPalco
        comoEstaHoje={() => ({ recortes: {} }) as PalcoShortPreset} onAplicar={vi.fn()} ocupado={false}
        antesDeGuardar={(foto, anterior) => confirmarSemJanela(foto, { plano: { recortes: [] }, anterior })}
      />,
      clienteSemRede((qc) =>
        qc.setQueryData(['layout-presets', 'palco_short'], [{ id: 'p1', nome: 'Meu', tipo: 'palco_short', payload: { recortes: doPreset } }]),
      ),
    );
  };

  it('regravar diz que apaga as janelas, e desistir não grava', async () => {
    await abrir({ pessoa: PESSOA });
    await tela.disparar(tela.botao('regravar'), 'onClick');
    expect(confirmar.mock.calls[0][0]).toContain('apaga as janelas dele');
    expect(h.gravados).toHaveLength(0);
  });

  it('confirmado, grava', async () => {
    confirmar.mockReturnValue(true);
    await abrir({ pessoa: PESSOA });
    await tela.disparar(tela.botao('regravar'), 'onClick');
    await assentar();
    expect(recortesGravados()).toEqual([{}]);
  });

  it('salvar um novo também avisa', async () => {
    await abrir({});
    await tela.disparar(campo(tela, 'nome'), 'onChange', { target: { value: 'Novo' } });
    await tela.disparar(tela.botao('Salvar'), 'onClick');
    expect(confirmar.mock.calls[0][0]).toContain('não tem janela marcada');
    expect(h.gravados).toHaveLength(0);
  });
});

describe('no palco novo aberto pelos padrões', () => {
  const abrir = async (trecho: object, palcoPadrao = '', presetId: string | null = null) => {
    const base = { id: 's1', numero: 1, recortes_palco: {}, ajustes_palco: {}, palco_preset: '', ...trecho } as unknown as ShortSugerido;
    tela = await montarDialogo(
      <PresetDoPalcoModal
        onClose={vi.fn()} corteId="c1" presetId={presetId} base={base} fonte={{ largura: 640, altura: 360 }}
        video={{ current: null }} tempoAtualSeg={0}
      />,
      clienteSemRede((qc) => {
        qc.setQueryData(['layout-presets', 'palco_short'], [{ id: 'p1', nome: 'Meu', tipo: 'palco_short', payload: { recortes: { pessoa: PESSOA } } }]);
        qc.setQueryData(['shorts', 'palco-padrao', 'c1'], { palco_padrao: palcoPadrao, disponiveis: [] });
      }),
    );
    await assentar();
  };
  const criar = async () => {
    await tela.disparar(campo(tela, 'nome'), 'onChange', { target: { value: 'Novo' } });
    await tela.disparar(tela.botao('Criar preset'), 'onClick');
    await assentar();
  };

  it('avisa quando o trecho não tem janela, e desistir não cria', async () => {
    await abrir({});
    await criar();
    expect(confirmar.mock.calls[0][0]).toContain('não tem janela marcada');
    expect(h.gravados).toHaveLength(0);
  });

  it('leva as janelas que o trecho tira do próprio preset de recortes', async () => {
    h.plano = { regioes: { pessoa: PESSOA }, recortes: [{ regiao: 'pessoa' }] };
    await abrir({ palco_preset: 'recortes-da-terca' });
    await criar();
    expect(confirmar).not.toHaveBeenCalled();
    expect(recortesGravados()).toEqual([{ pessoa: PESSOA }]);
  });

  it('partindo do padrão, a prévia é a dele, e não a do preset de recortes do trecho', async () => {
    await abrir({ palco_preset: 'recortes-da-terca' }, 'p1');
    expect(JSON.stringify(h.simulados[0])).toContain('"palco_preset":""');
    await criar();
    expect(recortesGravados()).toEqual([{ pessoa: PESSOA }]);
  });

  it('espera saber as janelas do preset de recortes antes de deixar criar', async () => {
    h.preso = true;
    await abrir({ palco_preset: 'recortes-da-terca' });
    await tela.disparar(campo(tela, 'nome'), 'onChange', { target: { value: 'Novo' } });
    expect(tela.botao('Criar preset').props.disabled).toBe(true);
  });

  it('editar um preset e tirar as janelas dele pergunta, mesmo com as do corte marcadas', async () => {
    h.plano = { regioes: { pessoa: PESSOA }, recortes: [{ regiao: 'pessoa' }] };
    await abrir({}, 'p1', 'p1');
    await tela.disparar(tela.botao('tirar janelas'), 'onClick');
    await tela.disparar(tela.botao('Salvar alterações'), 'onClick');
    expect(confirmar.mock.calls[0]?.[0]).toContain('apaga as janelas dele');
    expect(h.gravados).toHaveLength(0);
  });
});
