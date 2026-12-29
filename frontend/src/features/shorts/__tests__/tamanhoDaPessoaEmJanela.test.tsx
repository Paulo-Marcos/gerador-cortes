import type { QueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { assentar, No } from '@/components/ui/__tests__/domDeElementos';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { CANVAS, enquadrarRecorte, fatorSemDeformar, redimensionarPalco, type Retangulo } from '../arrastarSlot';
import { DefinirPalcoModal } from '../DefinirPalcoModal';
import { PlayerDoBruto } from '../PlayerDoBruto';
import { PALCO_KEY } from '../useShortsDoCorte';
import type { AtualizarShortBody, PlanoDesenhavel, ShortSugerido } from '../shortsApi';

// O tamanho na "Pessoa em janela": a janela no quadro e quanto da live entra nela.

vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
  globalThis.requestAnimationFrame = () => 0;
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('../PalcoPrevia', () => ({ PalcoPrevia: () => null }));
vi.mock('../EditorDeRecorte', () => ({ EditorDeRecorte: () => null }));
vi.mock('../AmostrasDeFonte', () => ({ AmostrasDeFonte: () => null }));
vi.mock('../PalcoDoCorte', () => ({ PalcoDoCorte: () => null }));
vi.mock('@/features/channels/EstiloNoModal', () => ({ EstiloNoModal: () => null, FundosDoLimpo: () => null }));
vi.mock('@/features/channels/PalcoDoTipoNoModal', () => ({ PalcoDoTipoNoModal: () => null }));

// O espelho do vídeo pede um canvas, que o DOM de mentira não tem.
Object.assign(No.prototype, { getContext: () => null });

const LIVE = { largura: 1920, altura: 1080 };
const RECORTE = { x: 600, y: 200, w: 600, h: 600 };
const INTEIRA = { x: 0, y: 352, w: 1080, h: 1080 };
const proporcao = (r: Retangulo) => r.w / r.h;
const dentro = (r: Retangulo, l: { largura: number; altura: number }) =>
  r.x >= 0 && r.y >= 0 && r.x + r.w <= l.largura && r.y + r.h <= l.altura;

const trecho = (mais: object = {}) =>
  ({
    id: 's1', numero: 1, titulo: 'Trecho', inicio_seg: 0, fim_seg: 30, duracao_seg: 30, segmentos: [],
    ajustes_palco: {}, recortes_palco: {}, palco_preset: '', moldura: 'palco', arranjo_palco: '',
    fundo_editorial: '', legenda_cor: '', legenda_fonte: '', ...mais,
  }) as unknown as ShortSugerido;
const planoCom = (janela: Retangulo, recorte: Retangulo, arranjo = 'pessoa_em_janela') =>
  ({
    arranjo, arranjos: [], regioes: { pessoa: recorte }, recortes: [], slots: { pessoa: janela }, ajustados: [],
  }) as unknown as PlanoDesenhavel;

describe('o recorte da pessoa, em torno do centro', () => {
  it('mais perto mostra menos da live, no mesmo centro e na mesma proporção', () => {
    expect(enquadrarRecorte(RECORTE, 0.5, LIVE)).toEqual({ x: 750, y: 350, w: 300, h: 300 });
  });

  it('na borda da live desliza para dentro, sem mudar de proporção', () => {
    const noCanto = enquadrarRecorte({ x: 0, y: 780, w: 400, h: 300 }, 1.5, LIVE);
    expect(noCanto).toEqual({ x: 0, y: 630, w: 600, h: 450 });
  });

  it('para de crescer quando encosta nos dois lados da live', () => {
    const maior = enquadrarRecorte({ x: 100, y: 100, w: 800, h: 800 }, 3, LIVE);
    expect(maior).toMatchObject({ w: 1080, h: 1080, y: 0 });
    expect(dentro(maior, LIVE)).toBe(true);
  });

  it('não some de tão perto', () => {
    expect(enquadrarRecorte({ x: 0, y: 0, w: 80, h: 60 }, 0.01, LIVE)).toMatchObject({ w: 53, h: 40 });
  });
});

describe('a janela para sem deformar', () => {
  it('perto dos 100% cresce só o que cabe, nos dois lados', () => {
    const blocos = { pessoa: { x: 20, y: 400, w: 1040, h: 780 } };
    const { pessoa } = redimensionarPalco(blocos, fatorSemDeformar(blocos, 1.05));
    expect(pessoa).toMatchObject({ w: 1080, h: 810 });
    expect(dentro(pessoa, CANVAS)).toBe(true);
  });
});

interface Estado {
  plano: PlanoDesenhavel;
  ocupado: boolean;
  falhou: boolean;
  short: ShortSugerido;
}

describe('a seção do tamanho no modal', () => {
  let tela: Tela | undefined;
  afterEach(async () => {
    await tela?.limpar();
    tela = undefined;
  });
  const abrir = async ({
    janela = INTEIRA, recorte = RECORTE, arranjo = 'pessoa_em_janela', short = trecho(), rascunho = false, fonte = LIVE,
    semear = (_: QueryClient) => undefined as void,
  } = {}) => {
    const aplicou = vi.fn<(mudanca: AtualizarShortBody) => void>();
    const mudarPlano: { atual: (mais: Partial<Estado>) => void } = { atual: () => undefined };
    function Montado() {
      const [estado, setEstado] = useState<Estado>({ plano: planoCom(janela, recorte, arranjo), ocupado: false, falhou: false, short });
      mudarPlano.atual = (mais) => setEstado((atual) => ({ ...atual, ...mais }));
      return (
        <DefinirPalcoModal
          open onClose={() => undefined} short={estado.short} corteId="c1" plano={estado.plano} fonte={fonte}
          video={{ current: null }} ocupado={estado.ocupado} gravacaoFalhou={estado.falhou} tempoAtualSeg={0} onAplicar={aplicou}
          rascunho={rascunho ? { campos: {}, titulo: 'Editar', rodape: null } : undefined}
        />
      );
    }
    tela = await montarDialogo(<Montado />, clienteSemRede((qc) => {
      qc.setQueryData(['layout-presets', 'palco_short'], []);
      semear(qc);
    }));
    const mudar = async (mais: Partial<Estado>) => {
      mudarPlano.atual(mais);
      await assentar();
    };
    return { aplicou, mudar, chegar: (plano: PlanoDesenhavel, ocupado = false) => mudar({ plano, ocupado }) };
  };
  const botao = (rotulo: string) =>
    tela!.achar((n) => n.nodeName === 'BUTTON' && (n.props['aria-label'] === rotulo || n.textContent.trim() === rotulo))[0];
  const clicar = (rotulo: string) => tela!.disparar(botao(rotulo), 'onClick');
  const janelas = (aplicou: ReturnType<typeof vi.fn>) =>
    aplicou.mock.calls.map(([m]) => (m as { ajustes_palco: Record<string, Retangulo> }).ajustes_palco.pessoa.w);
  const recortes = (aplicou: ReturnType<typeof vi.fn>) =>
    aplicou.mock.calls.map(([m]) => (m as { recortes_palco: Record<string, Retangulo> }).recortes_palco.pessoa);

  it('com 100% da largura, "aumentar" não estica a pessoa na altura', async () => {
    await abrir();
    expect(botao('Aumentar o palco').props.disabled).toBe(true);
    expect(botao('Diminuir o palco').props.disabled).toBe(false);
  });

  it('a janela já esticada segue como está, e diminui na proporção dela', async () => {
    const esticada = { x: 0, y: 297, w: 1080, h: 1296 };
    const { aplicou } = await abrir({ janela: esticada });
    expect(aplicou).not.toHaveBeenCalled();
    await clicar('Diminuir o palco');
    const nova = aplicou.mock.calls[0][0].ajustes_palco!.pessoa as Retangulo;
    expect(proporcao(nova)).toBeCloseTo(proporcao(esticada), 2);
  });

  it('nos outros arranjos, "aumentar" continua cobrindo a altura', async () => {
    const { aplicou } = await abrir({ arranjo: 'dividida_empilhada' });
    expect(botao('Aumentar o palco').props.disabled).toBe(false);
    await clicar('Aumentar o palco');
    expect(aplicou.mock.calls[0][0].ajustes_palco!.pessoa).toMatchObject({ w: 1080, h: 1134 });
  });

  it('cliques seguidos somam mesmo antes de o servidor responder', async () => {
    const { aplicou } = await abrir();
    for (let i = 0; i < 4; i += 1) await clicar('Diminuir o palco');
    expect(janelas(aplicou)).toEqual([1029, 980, 933, 889]);
  });

  it('o plano atrasado, do clique anterior, não desfaz o clique que está gravando', async () => {
    const { aplicou, chegar } = await abrir();
    await clicar('Diminuir o palco');
    await clicar('Diminuir o palco');
    await chegar(planoCom({ ...INTEIRA, w: 1029, h: 1029 }, RECORTE), true);
    await chegar(planoCom({ ...INTEIRA, w: 1029, h: 1029 }, RECORTE), true);
    await clicar('Diminuir o palco');
    expect(janelas(aplicou).at(-1)).toBe(933);
  });

  it('depois que o plano novo chega, o clique parte dele', async () => {
    const { aplicou, chegar } = await abrir();
    await clicar('Diminuir o palco');
    await chegar(planoCom({ x: 140, y: 400, w: 800, h: 800 }, RECORTE));
    await clicar('Diminuir o palco');
    expect(janelas(aplicou).at(-1)).toBe(762);
  });

  // Nestes três o plano não muda de referência: voltou ao mesmo valor, ou nem veio.
  it('depois de "voltar ao tamanho do arranjo", o clique parte do arranjo', async () => {
    const { aplicou } = await abrir();
    await clicar('Diminuir o palco');
    await clicar('Diminuir o palco');
    await clicar('voltar ao tamanho do arranjo');
    await clicar('Diminuir o palco');
    expect(aplicou.mock.calls.at(-1)![0].ajustes_palco!.pessoa).toMatchObject({ w: 1029 });
  });

  it('gravação que falhou não conta: o clique seguinte parte do que está na tela', async () => {
    const { aplicou, mudar } = await abrir();
    await clicar('Diminuir o palco');
    await clicar('Diminuir o palco');
    await mudar({ falhou: true });
    await clicar('Diminuir o palco');
    expect(janelas(aplicou)).toEqual([1029, 980, 1029]);
  });

  it('trocar de trecho não leva o pedido do anterior, nem com a gravação em curso', async () => {
    const { aplicou, mudar } = await abrir();
    await clicar('mais perto');
    const outro = { x: 100, y: 100, w: 300, h: 300 };
    await mudar({ short: trecho({ id: 's2' }), plano: planoCom(INTEIRA, outro), ocupado: true });
    await mudar({ ocupado: false });
    await clicar('mais perto');
    expect(recortes(aplicou).map((r) => r.w)).toEqual([571, 286]);
  });

  it('o clique em "aumentar" perto dos 100% para sem deformar', async () => {
    const { aplicou } = await abrir({ janela: { x: 20, y: 400, w: 1040, h: 1040 } });
    await clicar('Aumentar o palco');
    expect(aplicou.mock.calls[0][0].ajustes_palco!.pessoa).toMatchObject({ w: 1080, h: 1080 });
  });

  it('o recorte cresce até a largura da live, e não até a do short', async () => {
    const { aplicou } = await abrir({ recorte: { x: 100, y: 100, w: 1200, h: 400 } });
    await clicar('mais longe');
    expect(recortes(aplicou)[0]).toMatchObject({ w: 1260, h: 420 });
  });

  it('no menor recorte, "mais perto" não cria um enquadramento igual ao herdado', async () => {
    await abrir({ recorte: { x: 100, y: 100, w: 40, h: 40 } });
    expect(botao('mais perto').props.disabled).toBe(true);
  });

  it('com a gravação em curso, o enquadramento espera', async () => {
    const { mudar } = await abrir();
    await mudar({ ocupado: true });
    expect(botao('mais perto').props.disabled).toBe(true);
  });

  it('diz quanto da live aparece', async () => {
    await abrir();
    expect(tela!.texto()).toContain('31% da largura da live');
  });

  it.each([true, false])('mais perto e mais longe gravam o recorte da pessoa, e só ele (preset: %s)', async (rascunho) => {
    const tela_ = { x: 0, y: 0, w: 900, h: 500 };
    const { aplicou } = await abrir({ rascunho, short: trecho({ recortes_palco: { tela: tela_ } }) });
    await clicar('mais perto');
    await clicar('mais perto');
    await clicar('mais longe');
    expect(recortes(aplicou).map((r) => r.w)).toEqual([571, 544, 571]);
    expect(aplicou.mock.calls[0][0]).toEqual({
      recortes_palco: { tela: tela_, pessoa: { x: 615, y: 215, w: 571, h: 571 } },
    });
  });

  it('não vai mais longe que o quadro da live', async () => {
    await abrir({ recorte: { x: 300, y: 0, w: 1080, h: 1080 } });
    expect(botao('mais longe').props.disabled).toBe(true);
    expect(botao('mais perto').props.disabled).toBe(false);
  });

  it('sem a resolução do vídeo, espera em vez de gravar um recorte errado', async () => {
    await abrir({ fonte: { largura: 0, altura: 0 } });
    expect(botao('mais perto').props.disabled).toBe(true);
    expect(botao('mais longe').props.disabled).toBe(true);
  });

  it('avisa que mexer cria um enquadramento só do trecho', async () => {
    await abrir();
    expect(tela!.texto()).toContain('mexer aqui cria um só para ele');
    expect(botao('voltar ao enquadramento do corte')).toBeUndefined();
  });

  const proprio = trecho({ recortes_palco: { pessoa: RECORTE, tela: { x: 0, y: 0, w: 900, h: 500 } } });
  const doCorte = (regioes: object, presets: object[] = []) => (qc: QueryClient) => {
    qc.setQueryData([...PALCO_KEY, 'corte', 'c1'], { regioes, preset: '', presets_disponiveis: presets });
  };
  const doPadrao = (recortes: object) => (qc: QueryClient) => {
    doCorte({})(qc);
    qc.setQueryData(['shorts', 'palco-padrao', 'c1'], { palco_padrao: 'p1' });
    qc.setQueryData(['layout-presets', 'palco_short'], [{ id: 'p1', nome: 'P', tipo: 'palco_short', payload: { recortes } }]);
  };

  it.each([
    ['do corte', doCorte({ pessoa: RECORTE })],
    ['do palco padrão', doPadrao({ pessoa: RECORTE })],
  ])('com enquadramento próprio sobre o %s, diz isso e oferece voltar', async (_, semear) => {
    const { aplicou } = await abrir({ short: proprio, semear });
    expect(tela!.texto()).toContain('Este trecho tem enquadramento próprio');
    await clicar('voltar ao enquadramento do corte');
    expect(aplicou).toHaveBeenCalledExactlyOnceWith({ recortes_palco: { tela: { x: 0, y: 0, w: 900, h: 500 } } });
  });

  it('depois de voltar ao do corte, o clique não parte do enquadramento largado', async () => {
    const { aplicou } = await abrir({ short: proprio, semear: doCorte({ pessoa: RECORTE }) });
    await clicar('mais perto');
    await clicar('voltar ao enquadramento do corte');
    await clicar('mais perto');
    expect(aplicou.mock.calls.at(-1)![0].recortes_palco!.pessoa).toMatchObject({ w: 571 });
  });

  it.each([
    ['o corte não tem a pessoa marcada', proprio, doCorte({ tela: RECORTE })],
    ['o palco padrão só marca a tela', proprio, doPadrao({ tela: RECORTE })],
    [
      'o preset de recortes do trecho só marca a tela',
      { ...proprio, palco_preset: 'r1' },
      doCorte({ pessoa: RECORTE }, [{ id: 'r1', nome: 'R', regioes: ['tela'] }]),
    ],
  ])('não oferece voltar quando %s', async (_, short, semear) => {
    await abrir({ short, semear });
    expect(botao('voltar ao enquadramento do corte')).toBeUndefined();
    expect(tela!.texto()).toContain('Marcado só neste trecho');
  });

  it('no preset diz que vai junto, sem falar em trecho', async () => {
    await abrir({ rascunho: true, short: trecho({ recortes_palco: { pessoa: RECORTE } }) });
    expect(tela!.texto()).toContain('Vai junto no preset.');
    expect(botao('voltar ao enquadramento do corte')).toBeUndefined();
  });

  it('só aparece na pessoa em janela', async () => {
    await abrir({ arranjo: 'cheia' });
    expect(botao('mais perto')).toBeUndefined();
    expect(tela!.achar((n) => n.nodeName === 'SPAN' && n.textContent === 'janela')).toHaveLength(0);
  });

  it('os dois tamanhos têm nome: janela e enquadramento', async () => {
    await abrir();
    for (const nome of ['janela', 'enquadramento']) {
      expect(tela!.achar((n) => n.nodeName === 'SPAN' && n.textContent === nome)).toHaveLength(1);
    }
  });
});

describe('a resolução do bruto', () => {
  it('é lida mesmo quando os metadados chegaram antes da tela', async () => {
    const onMetadados = vi.fn();
    const pronto = { videoWidth: 1920, videoHeight: 1080, duration: 40 } as HTMLVideoElement;
    // Um `ref` que já aponta para o vídeo carregado: é o bruto que veio do cache.
    const video = { get current() { return pronto; }, set current(_) { /* o React tentaria trocar */ } };
    const player = (largura: number) => (
      <PlayerDoBruto
        corteId="c1" video={video} dimensoes={{ largura, altura: largura && 1080 }} emQuadro={undefined} temPalco={false}
        palcoNaTela={false} planoNaTela={null} legenda={null} onMetadados={onMetadados} onTempo={vi.fn()} aoBuscar={vi.fn()}
      />
    );
    const semMedida = await montarDialogo(player(0));
    expect(onMetadados).toHaveBeenCalledExactlyOnceWith({ largura: 1920, altura: 1080, duracao: 40 });
    await semMedida.limpar();

    onMetadados.mockReset();
    const medida = await montarDialogo(player(1920));
    expect(onMetadados).not.toHaveBeenCalled();
    await medida.limpar();
  });
});
