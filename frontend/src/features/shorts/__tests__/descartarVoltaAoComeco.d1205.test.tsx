import { useState, type ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { campo, clienteSemRede, fecharNoX, marcar, montarDialogo, perguntou, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { agendaKey } from '../useAgendaDoLote';
import { DefinirPalcoModal } from '../DefinirPalcoModal';
import { PublicarEmLoteModal } from '../PublicarEmLoteModal';
import type { ShortSugerido } from '../shortsApi';

// D-1205 (2ª rodada da auditoria): "Descartar" tem de descartar DE FATO. Na prateleira do
// corte o lote fica montado: sem o reset, o "Republicar" ligado e descartado voltaria
// ligado, e publicar subiria um segundo vídeo (D-590). E o palco do short, que "grava
// sozinho" com folga, perdia o último ajuste de quem fechasse dentro da folga.

// Nada de rede: um teste de tela nunca fala com um backend que esteja de pé.
vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});

const h = vi.hoisted(() => ({ gravou: [] as string[] }));

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('../PalcoPrevia', () => ({ PalcoPrevia: () => null }));
vi.mock('../LegendaPrevia', async (original) => ({
  ...(await original<typeof import('../LegendaPrevia')>()),
  LegendaArrastavel: () => null,
}));
vi.mock('../AmostrasDeFonte', () => ({ AmostrasDeFonte: () => null }));
vi.mock('../PalcoDoCorte', () => ({ PalcoDoCorte: () => null }));
vi.mock('@/features/channels/EstiloNoModal', () => ({ EstiloNoModal: () => null, FundosDoLimpo: () => null }));
vi.mock('@/features/channels/PalcoDoTipoNoModal', () => ({
  PalcoDoTipoNoModal: ({ rascunho, onMudar }: { rascunho: { nome: string }; onMudar: (r: { nome: string }) => void }) => (
    <input name="arroba" value={rascunho.nome} onChange={(e) => onMudar({ nome: e.target.value })} />
  ),
}));
// O contrato do rascunho: nasce ao abrir, some ao fechar, e `aplicar` grava o que há nele.
vi.mock('@/features/channels/usePalcoDoModal', async () => {
  const react = await import('react');
  return {
    usePalcoDoModal: ({ aberto }: { aberto: boolean }) => {
      const [rascunho, setRascunho] = react.useState<{ nome: string } | null>({ nome: '' });
      react.useEffect(() => {
        setRascunho((atual) => (aberto ? (atual ?? { nome: '' }) : null));
      }, [aberto]);
      const nada = () => undefined;
      return {
        rascunho,
        efetivo: {},
        componentes: null,
        estilo: 'atual',
        origem: 'canal',
        mudar: setRascunho,
        setEstilo: nada,
        paraPreset: nada,
        dePreset: nada,
        herdar: nada,
        salvando: false,
        aplicar: () => rascunho && h.gravou.push(rascunho.nome),
        mudou: Boolean(rascunho?.nome),
      };
    },
  };
});

const short = {
  id: 's1',
  numero: 1,
  titulo: 'Trecho um',
  status: 'renderizado',
  arquivo_short_path: 's1.mp4',
  inicio_seg: 0,
  fim_seg: 30,
  duracao_seg: 30,
  segmentos: [],
  ajustes_palco: {},
  recortes_palco: {},
  palco_preset: '',
  moldura: 'palco',
  arranjo_palco: '',
  fundo_editorial: '',
  legenda_cor: '',
  legenda_fonte: '',
} as unknown as ShortSugerido;

/** Como a prateleira do corte: o modal fica montado, só o `open` alterna. */
function Montado({ modal }: { modal: (aberto: boolean, fechar: () => void) => ReactNode }) {
  const [aberto, setAberto] = useState(true);
  return (
    <>
      <button type="button" onClick={() => setAberto(true)}>
        reabrir
      </button>
      {modal(aberto, () => setAberto(false))}
    </>
  );
}

let tela: Tela;
afterEach(async () => {
  await tela.limpar();
});

const descartar = async () => {
  await fecharNoX(tela);
  expect(perguntou(tela)).toBe(true);
  await tela.disparar(tela.botao('Descartar'), 'onClick');
  await assentar();
};
const reabrir = async () => {
  await tela.disparar(tela.botao('reabrir'), 'onClick');
  await assentar();
};
const botaoDe = (rotulo: string) =>
  tela.achar((n) => n.nodeName === 'BUTTON' && n.props['aria-label'] === rotulo)[0];
const apertado = (rotulo: string) => botaoDe(rotulo).props['aria-pressed'];

const jaNoAr = [{ alvo_id: 's1', plataforma: 'youtube_shorts', publicado_em: '2026-11-01T10:00:00' }];
const linha = {
  alvo_tipo: 'short',
  alvo_id: 's1',
  plataforma: 'youtube_shorts',
  agendar_para: '2026-12-05T18:00',
  intensidade: 'forte',
  motivo: '',
};

const abrirLote = async (selecaoInicial?: string[]) => {
  tela = await montarDialogo(
    <Montado
      modal={(aberto, fechar) => (
        <PublicarEmLoteModal
          open={aberto}
          onClose={fechar}
          corteId="c1"
          shorts={[short]}
          publicacoes={jaNoAr as never}
          selecaoInicial={selecaoInicial}
        />
      )}
    />,
    clienteSemRede((qc) => {
      qc.setQueryData(['shorts', 'lote', 'atual'], { lote: null });
      qc.setQueryData(agendaKey(['short:s1'], ['youtube_shorts']), { itens: [linha] });
    }),
  );
};

describe('publicar em lote: "Descartar" volta ao começo (D-1205)', () => {
  it('a rede marcada, o trecho e o "Republicar" voltam ao padrão quando o modal reabre', async () => {
    await abrirLote();
    await tela.disparar(botaoDe('TikTok'), 'onClick');
    await tela.disparar(botaoDe('Trecho um'), 'onClick');
    await marcar(tela, 'republicar', true);
    expect(campo(tela, 'republicar').props.checked).toBe(true);

    await descartar();
    await reabrir();

    expect(apertado('TikTok')).toBe(false);
    expect(apertado('Trecho um')).toBe(false);
    await tela.disparar(botaoDe('Trecho um'), 'onClick');
    expect(campo(tela, 'republicar').props.checked).toBe(false);
  });

  it('a data trocada numa linha da agenda volta à que a janela do canal propôs', async () => {
    // Com a seleção vinda da página, os alvos não mudam no reset: só o descarte solta a linha.
    await abrirLote(['s1']);
    await tela.digitar(campo(tela, 'agendar_para'), '2026-12-06T10:00');
    expect(campo(tela, 'agendar_para').props.value).toBe('2026-12-06T10:00');

    await descartar();
    await reabrir();

    expect(campo(tela, 'agendar_para').props.value).toBe('2026-12-05T18:00');
  });
});

describe('palco do short: fechar dentro da folga grava o último ajuste (D-1205)', () => {
  const FOLGA_MS = 700;
  beforeEach(() => {
    h.gravou.length = 0;
    // A folga nunca vence aqui: o que for gravado, foi pelo fechar.
    const real = globalThis.setTimeout;
    vi.stubGlobal('setTimeout', ((f: () => void, ms?: number, ...resto: unknown[]) =>
      ms === FOLGA_MS ? 0 : real(f, ms, ...(resto as []))) as typeof setTimeout);
  });
  afterEach(() => vi.unstubAllGlobals());

  const abrirPalco = async () => {
    tela = await montarDialogo(
      <Montado
        modal={(aberto, fechar) => (
          <DefinirPalcoModal
            open={aberto}
            onClose={fechar}
            short={short}
            corteId="c1"
            plano={null}
            fonte={{ largura: 1920, altura: 1080 }}
            video={{ current: null }}
            ocupado={false}
            tempoAtualSeg={0}
            onAplicar={() => undefined}
          />
        )}
      />,
      clienteSemRede((qc) => qc.setQueryData(['layout-presets', 'palco_short'], [])),
    );
  };

  it('mexeu e fechou: grava na hora, sem perguntar (o palco salva sozinho)', async () => {
    await abrirPalco();
    await tela.digitar(campo(tela, 'arroba'), '@outro');

    await fecharNoX(tela);
    await assentar();

    expect(perguntou(tela)).toBe(false);
    expect(h.gravou).toEqual(['@outro']);
  });

  it('abriu e fechou sem mexer: não grava nada', async () => {
    await abrirPalco();
    await fecharNoX(tela);
    await assentar();
    expect(h.gravou).toEqual([]);
  });
});
