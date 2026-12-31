import { useEffect, useState, type RefObject } from 'react';
import type { PlayerHandle } from '@/hooks/useVideoPlayer';
import { fontesDisponiveis, type VideoFontePos } from './postProductionNavigation';

/** Quanto antes do ponto a Pós começa: a emenda se julga ouvindo a frase que chega nela. */
export const ANTECEDENCIA_NA_POS_SEG = 4;

export interface TrechoNaPos {
  seg: number;
  /** O vídeo de que `seg` é o tempo: noutro, o mesmo segundo seria outra fala. */
  fonte: VideoFontePos;
}

interface Entrada {
  corteId: string;
  playerRef: RefObject<PlayerHandle | null>;
  fases: { raw: boolean; grade: boolean; encode: boolean } | undefined;
  /** O render em curso segura o vídeo do player: ouvir a nota o solta. */
  soltarVideo: () => void;
  aoFaltarVideo: () => void;
}

/**
 * RN-80: toca o vídeo da Pós num ponto, no vídeo de que o ponto é. Trocar de vídeo remonta o
 * player, então quem o move é um efeito, depois da troca.
 */
export function useTocarNaPos({ corteId, playerRef, fases, soltarVideo, aoFaltarVideo }: Entrada) {
  const [escolha, setEscolha] = useState<{ corteId: string; fonte: VideoFontePos } | null>(null);
  const [pedido, setPedido] = useState<{ seg: number } | null>(null);

  useEffect(() => {
    if (!pedido) return;
    playerRef.current?.seekTo(Math.max(0, pedido.seg - ANTECEDENCIA_NA_POS_SEG));
    playerRef.current?.play();
  }, [pedido, playerRef]);

  function tocar({ seg, fonte }: TrechoNaPos) {
    const disponiveis = fontesDisponiveis({
      brutoDisponivel: fases?.raw !== false,
      gradedDisponivel: Boolean(fases?.grade),
      videoPronto: Boolean(fases?.encode),
    });
    if (!disponiveis.includes(fonte)) return aoFaltarVideo();
    soltarVideo();
    setEscolha({ corteId, fonte });
    setPedido({ seg });
  }

  /** Fechado o motivo, a Pós volta ao vídeo que mostraria sem ele. */
  const largar = () => setEscolha(null);

  return { fonteEscolhida: escolha?.corteId === corteId ? escolha.fonte : null, tocar, largar };
}
