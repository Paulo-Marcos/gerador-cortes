import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ComponentProps } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { PropsDoEditorFase1 } from '../EditorFase1';
import { EditorComPartes } from '../EditorComPartes';
import { situacaoDaAutomatica, type ParteAutomatica } from '../regrasDaParte';

let recebidas: PropsDoEditorFase1;
vi.mock('../EditorFase1', () => ({
  EditorFase1: (props: PropsDoEditorFase1) => {
    recebidas = props;
    return null;
  },
}));

describe('RN-64: a bancada grava os dois ajustes de sincronia no corte', () => {
  const onSincroniaChange = vi.fn();
  const onSeek = vi.fn();
  const play = vi.fn();
  const props = {
    corte: { id: 'c1', inicio_seg: 0, fim_seg: 100 },
    currentTime: 5,
    onSeek,
    playerRef: { current: { play } },
    onSincroniaChange,
  } as unknown as ComponentProps<typeof EditorComPartes>;

  beforeEach(() => {
    vi.clearAllMocks();
    renderToStaticMarkup(
      <QueryClientProvider client={new QueryClient()}>
        <EditorComPartes {...props} />
      </QueryClientProvider>,
    );
  });

  it('o do corte inteiro', () => {
    recebidas.onAudioOffsetChange(-120);
    expect(onSincroniaChange).toHaveBeenCalledExactlyOnceWith({ audio_offset_ms: -120 });
  });

  it('o das partes', () => {
    const partes = [{ inicio_seg: 10, fim_seg: 20, atraso_ms: 700, alvo: 'webcam' as const }];
    recebidas.porParte?.partes?.mudar(partes);
    expect(onSincroniaChange).toHaveBeenCalledExactlyOnceWith({ sincronia_por_parte: partes });
  });

  it('e tocar a parte leva o player até lá e o põe para tocar', () => {
    recebidas.porParte?.partes?.tocarDe(8);
    expect(onSeek).toHaveBeenCalledExactlyOnceWith(8);
    expect(play).toHaveBeenCalledOnce();
  });
});

describe('RN-64: webcam adiantada desde o zero da live', () => {
  const automatica = (trechos: ParteAutomatica['trechos']): ParteAutomatica => ({
    camada: 'webcam',
    inicio_seg: 0.3,
    fim_seg: 100,
    atraso_ms: -733,
    trechos,
    no_bruto: false,
  });

  it('com um segundo trecho que o bruto corrige, diz que corrige e deixa desligar', () => {
    expect(situacaoDaAutomatica(automatica([{ inicio_seg: 60, fim_seg: 100 }]), [], 0)).toEqual({
      texto: 'O próximo bruto corrige.',
      gestos: ['mudar', 'desligar'],
    });
  });

  it('sem trecho corrigido, diz por quê', () => {
    expect(situacaoDaAutomatica(automatica([]), [], 0).texto).toContain('antes do começo da live');
  });
});
