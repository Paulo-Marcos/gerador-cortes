import { afterEach, describe, expect, it, vi } from 'vitest';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { ColunaDeDecisoes } from '../ColunaDeDecisoes';
import { rotuloDaMudanca } from '../historicoDeEdicao';
import { AvisoDoRosto } from '../RostoNoTrecho';
import type { PlanoDesenhavel, ShortSugerido } from '../shortsApi';

// RN-62: com palco, a janela da câmera acompanha o rosto e o operador liga e desliga;
// sem palco, vale o botão que centra o 9:16. A tela só mostra o que age naquele trecho.

// Nada de rede: um teste de tela nunca fala com um backend que esteja de pé.
vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});

const short = {
  id: 's1',
  numero: 1,
  titulo: 'Trecho um',
  gancho: '',
  justificativa: '',
  status: 'sugerido',
  origem: 'ia',
  score: 9,
  inicio_seg: 0,
  fim_seg: 30,
  duracao_seg: 30,
  segmentos: [],
  ajustes_palco: {},
  recortes_palco: {},
  arranjo_palco: '',
  palco_short_preset: '',
  acompanhar_rosto: true,
} as unknown as ShortSugerido;

const planoCom = (rosto: PlanoDesenhavel['rosto']) => ({ rosto, recortes: [] }) as unknown as PlanoDesenhavel;

describe('o rosto nos ajustes do trecho', () => {
  let tela: Tela | undefined;
  const gravar = vi.fn();
  afterEach(async () => {
    await tela?.limpar();
    tela = undefined;
    gravar.mockReset();
  });

  const abrir = async (rosto: PlanoDesenhavel['rosto'], mudancas: Partial<ShortSugerido> = {}) => {
    const nada = () => undefined;
    const t = await montarDialogo(
      <ColunaDeDecisoes
        corteId="c1"
        shorts={[{ ...short, ...mudancas }]}
        emFocoId="s1"
        carregando={false}
        falhaDaLista={null}
        onTentarLista={nada}
        edicao={{ gravar, ocupado: false } as unknown as Parameters<typeof ColunaDeDecisoes>[0]['edicao']}
        tempoAtual={0}
        duracaoRegua={60}
        onSelecionar={nada}
        onTocar={nada}
        onBorda={nada}
        onIr={nada}
        onDefinirPalco={nada}
        onEscreverGancho={nada}
        onEditarPalcoPadrao={nada}
        onEditarGanchoPadrao={nada}
      />,
      clienteSemRede((qc) => {
        qc.setQueryData(['layout-presets', 'palco_short'], []);
        qc.setQueryData(['shorts', 'palco', 'desenho', 's1', ''], planoCom(rosto));
      }),
    );
    tela = t;
    await t.disparar(t.botao('ajustar'), 'onClick');
    return t;
  };
  const interruptor = (t: Tela) => t.achar((n) => n.props.role === 'switch')[0];

  it('com palco, o interruptor vem ligado, diz o resultado e desliga', async () => {
    const t = await abrir({ estado: 'no_rosto', motivo: 'A janela está centrada no rosto.' });

    expect(interruptor(t).props['aria-checked']).toBe(true);
    expect(t.texto()).toContain('A janela está centrada no rosto.');
    expect(t.texto()).not.toContain('enquadrar pelo rosto');

    await t.disparar(interruptor(t), 'onClick');
    expect(gravar).toHaveBeenCalledExactlyOnceWith('s1', { acompanhar_rosto: false });
  });

  it('no short que já existia vem desligado, e dá para ligar', async () => {
    const t = await abrir({ estado: 'desligado', motivo: 'No centro.' }, { acompanhar_rosto: false });

    expect(interruptor(t).props['aria-checked']).toBe(false);
    await t.disparar(interruptor(t), 'onClick');
    expect(gravar).toHaveBeenCalledExactlyOnceWith('s1', { acompanhar_rosto: true });
  });

  it('sem rosto, diz que ficou no centro e por quê', async () => {
    const t = await abrir({ estado: 'no_centro', motivo: 'A janela ficou no centro: rosto em 0 de 12 quadros.' });

    expect(t.texto()).toContain('A janela ficou no centro: rosto em 0 de 12 quadros.');
  });

  it('sem palco, sobra só o botão que age ali', async () => {
    const t = await abrir(null);

    expect(interruptor(t)).toBeUndefined();
    expect(t.texto()).toContain('enquadrar pelo rosto');
  });

  it('quando a janela não tem para onde andar, explica em vez de oferecer', async () => {
    const t = await abrir({ estado: 'indisponivel', motivo: 'Este arranjo não mostra a câmera.' });

    expect(interruptor(t)).toBeUndefined();
    expect(t.texto()).not.toContain('enquadrar pelo rosto');
    expect(t.texto()).toContain('Este arranjo não mostra a câmera.');
  });
});

describe('o aviso embaixo da prévia', () => {
  let tela: Tela | undefined;
  afterEach(async () => {
    await tela?.limpar();
    tela = undefined;
  });

  it.each([
    ['no_centro', true],
    ['no_limite', true],
    ['no_rosto', false],
    ['desligado', false],
    ['indisponivel', false],
  ] as const)('%s: aparece = %s', async (estado, aparece) => {
    tela = await montarDialogo(<AvisoDoRosto plano={planoCom({ estado, motivo: 'o motivo' })} />);
    expect(tela.texto().includes('o motivo')).toBe(aparece);
  });
});

it('o Ctrl+Z chama a mudança de "o enquadramento"', () => {
  expect(rotuloDaMudanca({ acompanhar_rosto: false })).toBe('o enquadramento');
});
