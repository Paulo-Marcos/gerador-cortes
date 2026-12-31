import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { clicar, montarComFoco, type No } from '@/features/editor/__tests__/domComFoco';
import { assentar } from '@/features/editor/__tests__/domMinimo';
import type { ApontamentoBruto } from '@/features/editor/avaliacao/api/avaliacaoBruto';
import { avaliacaoBrutoKey } from '@/features/editor/avaliacao/useAvaliacaoBruto';
import { MotivoEmAvaliacao } from '../MotivoEmAvaliacao';
import { motivoPedido } from '../postProductionNavigation';
import { ANTECEDENCIA_NA_POS_SEG, useTocarNaPos } from '../useTocarNaPos';

// RN-80: ouvir na Pós, julgar, e ir corrigir ou seguir para o próximo motivo.

const motivo = (rotulo: string, muda: Partial<ApontamentoBruto> = {}): ApontamentoBruto => ({
  tipo: 't', rotulo, gravidade: 'media', momento: '01:00', descricao: `Por que ${rotulo}.`, live_seg: 700, momento_no_bruto_seg: 60, ...muda,
});
const NOTA = {
  id: 'av-1',
  video_na_pos: 'raw',
  apontamentos: [
    motivo('Emenda abrupta'),
    motivo('Saiu do vídeo', { momento_no_bruto_seg: null, sem_momento_no_bruto: 'removido', live_seg: 800 }),
    motivo('Repetição', { momento_no_bruto_seg: 90 }),
  ],
};

const h = { onTocar: vi.fn(), onPausar: vi.fn(), onFechar: vi.fn(), onde: '' };
let cache: QueryClient;
let tela: ReturnType<typeof montarComFoco> | null = null;
beforeEach(() => {
  h.onTocar.mockClear();
  h.onPausar.mockClear();
  h.onFechar.mockClear();
});
afterEach(async () => {
  await tela?.limpar();
  tela = null;
});

function Onde() {
  const { pathname, search } = useLocation();
  h.onde = pathname + search;
  return null;
}
async function montar(no: ReactNode, endereco: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false, gcTime: Infinity } } });
  qc.setQueryData(avaliacaoBrutoKey('c1'), NOTA);
  cache = qc;
  tela = montarComFoco(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[endereco]}>
        <Onde />
        {no}
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await assentar();
}
const POS = '/projetos/p1/post-production?corte=c1';
const abrir = (busca: string, pronto = true) =>
  montar(<MotivoEmAvaliacao projetoId="p1" corteId="c1" pronto={pronto} onTocar={h.onTocar} onPausar={h.onPausar} onFechar={h.onFechar} />, POS + busca);
const texto = () => tela!.documento.body.textContent;
const achar = (trecho: string) =>
  tela!.documento.body.achar(
    (n) => ['BUTTON', 'A'].includes(n.nodeName) && (n.textContent.includes(trecho) || n.getAttribute('aria-label') === trecho),
  );
const clicarEm = async (no: No | null) => {
  clicar(no!);
  await assentar();
};

describe('RN-80 · o motivo em avaliação', () => {
  it('aberta num motivo, a Pós o mostra e o toca no vídeo de que o tempo é', async () => {
    await abrir('&nota=av-1&motivo=0');
    expect(texto()).toContain('Motivo 1 de 3 · Emenda abrupta 01:00');
    expect(texto()).toContain('Por que Emenda abrupta.');
    expect(h.onTocar.mock.calls).toEqual([[{ seg: 60, fonte: 'raw' }]]);
  });

  it('espera saber que vídeos o corte tem antes de tocar', async () => {
    await abrir('&nota=av-1&motivo=0', false);
    expect(texto()).toContain('Emenda abrupta');
    expect(h.onTocar).not.toHaveBeenCalled();
  });

  it('"Tocar de novo" toca o mesmo ponto', async () => {
    await abrir('&nota=av-1&motivo=2');
    await clicarEm(achar('Tocar de novo'));
    expect(h.onTocar.mock.calls).toEqual([[{ seg: 90, fonte: 'raw' }], [{ seg: 90, fonte: 'raw' }]]);
  });

  it('"Corrigir na tela de corte" abre o mesmo ponto lá', async () => {
    await abrir('&nota=av-1&motivo=0');
    expect(achar('Corrigir na tela de corte')!.getAttribute('href')).toBe('/projetos/p1/cortes/c1?fase=1&ponto=700');
  });

  it('o próximo passa por todos, e no que não toca para o vídeo e diz por quê', async () => {
    await abrir('&nota=av-1&motivo=0');
    await clicarEm(achar('Próximo motivo'));
    expect(texto()).toContain('Motivo 2 de 3 · Saiu do vídeo');
    expect(texto()).toContain('o trecho foi removido dele');
    expect(achar('Tocar de novo')).toBeNull();
    expect(h.onPausar).toHaveBeenCalledTimes(1);
    await clicarEm(achar('Próximo motivo'));
    expect(h.onTocar.mock.calls.at(-1)).toEqual([{ seg: 90, fonte: 'raw' }]);
    expect(achar('Próximo motivo')!.getAttribute('title')).toBe('Este é o último motivo da nota');
  });

  it('fechar tira a faixa e fica na Pós', async () => {
    await abrir('&nota=av-1&motivo=0');
    await clicarEm(achar('Fechar o motivo'));
    expect(texto()).toBe('');
    expect(h.onde).toBe(POS);
    expect(h.onFechar).toHaveBeenCalledTimes(1);
  });

  it('trocar de motivo não é fechar', async () => {
    await abrir('&nota=av-1&motivo=0');
    await clicarEm(achar('Próximo motivo'));
    expect(h.onFechar).not.toHaveBeenCalled();
  });

  it('se o tempo muda com a releitura da nota, toca no tempo certo; se não muda, não repete', async () => {
    await abrir('&nota=av-1&motivo=0');
    const reler = async (muda: Partial<ApontamentoBruto>) => {
      const [primeiro, ...outros] = NOTA.apontamentos;
      cache.setQueryData(avaliacaoBrutoKey('c1'), { ...NOTA, apontamentos: [{ ...primeiro, ...muda }, ...outros] });
      await assentar();
    };
    await reler({ descricao: 'Outra frase.' });
    expect(h.onTocar).toHaveBeenCalledTimes(1);
    await reler({ momento_no_bruto_seg: 30 });
    expect(h.onTocar.mock.calls).toEqual([[{ seg: 60, fonte: 'raw' }], [{ seg: 30, fonte: 'raw' }]]);
  });

  it('avisa quando o vídeo tem outros trechos que os da nota', async () => {
    await abrir('&nota=av-1&motivo=0');
    expect(texto()).not.toContain('outros trechos');
    cache.setQueryData(avaliacaoBrutoKey('c1'), { ...NOTA, mesmos_trechos: false });
    await assentar();
    expect(texto()).toContain('A nota avaliou o corte com outros trechos removidos');
  });

  it.each(['', '&nota=av-velha&motivo=0', '&nota=av-1&motivo=9', '&nota=av-1&motivo=x'])(
    'sem motivo desta nota no endereço ("%s"), não há faixa nem som',
    async (busca) => {
      await abrir(busca);
      expect(texto()).toBe('');
      expect(h.onTocar).not.toHaveBeenCalled();
    },
  );

  it('o endereço ilegível não vira o motivo zero', () => {
    expect(motivoPedido(new URLSearchParams('nota=a&motivo='))).toBeNull();
    expect(motivoPedido(new URLSearchParams('nota=a&motivo=2'))).toEqual({ notaId: 'a', indice: 2 });
  });
});

describe('RN-80 · tocar no player da Pós', () => {
  const player = { seekTo: vi.fn(), play: vi.fn() };
  const soltarVideo = vi.fn();
  const aoFaltarVideo = vi.fn();
  let fonte: string | null = null;

  function Pos({ corteId, seg, raw }: { corteId: string; seg: number; raw: boolean }) {
    const { fonteEscolhida, tocar, largar } = useTocarNaPos({
      corteId,
      playerRef: { current: player as never },
      fases: { raw, grade: true, encode: true },
      soltarVideo,
      aoFaltarVideo,
    });
    fonte = fonteEscolhida;
    return (
      <>
        <button onClick={() => tocar({ seg, fonte: 'raw' })}>tocar</button>
        <button onClick={largar}>largar</button>
      </>
    );
  }
  beforeEach(() => {
    [player.seekTo, player.play, soltarVideo, aoFaltarVideo].forEach((f) => f.mockClear());
  });

  it('escolhe o vídeo do ponto e começa alguns segundos antes, sem passar do início', async () => {
    await montar(<Pos corteId="c1" seg={60} raw />, '/');
    expect(fonte).toBeNull();
    await clicarEm(achar('tocar'));
    expect(fonte).toBe('raw');
    expect(player.seekTo.mock.calls).toEqual([[60 - ANTECEDENCIA_NA_POS_SEG]]);
    expect(player.play).toHaveBeenCalledTimes(1);
    expect(soltarVideo).toHaveBeenCalledTimes(1);
    await tela!.limpar();
    await montar(<Pos corteId="c1" seg={1} raw />, '/');
    await clicarEm(achar('tocar'));
    expect(player.seekTo.mock.calls.at(-1)).toEqual([0]);
  });

  it('largar devolve à Pós a escolha do vídeo', async () => {
    await montar(<Pos corteId="c1" seg={60} raw />, '/');
    await clicarEm(achar('tocar'));
    expect(fonte).toBe('raw');
    await clicarEm(achar('largar'));
    expect(fonte).toBeNull();
  });

  it('se o vídeo do ponto saiu do disco, avisa em vez de tocar outro', async () => {
    await montar(<Pos corteId="c1" seg={60} raw={false} />, '/');
    await clicarEm(achar('tocar'));
    expect(aoFaltarVideo).toHaveBeenCalledTimes(1);
    expect(player.seekTo).not.toHaveBeenCalled();
    expect(fonte).toBeNull();
  });
});
