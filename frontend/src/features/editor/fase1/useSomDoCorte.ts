import { useCallback, useState } from 'react';
import type { EstadoLipSync } from '@/hooks/useLipSyncPreview';
import type { PartesDoSom } from './usePartesDaSincronia';
import type { PreviaDaParte } from './ImagemDaParte';

// D-1095 (E7): a pergunta do som mora na aba Decisões, mas o preview ao vivo
// precisa do <video>, que mora no player. O estado sobe para o EditorFase1, pai
// dos dois: a pergunta liga o fone, o player toca o áudio deslocado e devolve
// em que pé o preview está (carregando, pronto, erro).

export interface SomDoCorte {
  offsetMs: number;
  mudarOffset: (ms: number) => void;
  /** Há proxy de áudio do corte para ouvir o deslocamento. */
  podeOuvir: boolean;
  ouvindo: boolean;
  estadoDoPreview: EstadoLipSync;
  alternarOuvir: () => void;
  pararDeOuvir: () => void;
  /** "Está certo": a pergunta respondida nesta visita (decisão do Paulo, 10/11/2026). */
  certo: boolean;
  marcarCerto: () => void;
  /** Liga o fone sem alternar: o "Ver" de uma parte (RN-64). */
  ouvir?: () => void;
  /** RN-64: as partes do corte com sincronia própria. */
  partes?: PartesDoSom;
}

/** RN-64: o ajuste por parte, para a pergunta (`partes`) e para o player (`naPrevia`). */
export interface SincroniaPorParte {
  partes: PartesDoSom;
  naPrevia: PreviaDaParte;
}

interface EntradaDoSom extends Partial<SincroniaPorParte> {
  corteId: string;
  /** Proxy de áudio do corte e o tempo de vídeo (s) em que ele começa. */
  audioPreviewSrc?: string;
  audioPreviewStartSec?: number;
  audioOffsetMs?: number;
  onAudioOffsetChange: (ms: number) => void;
}

/** O som do corte: a pergunta 3 recebe `som`; o player, `noPlayer`. */
export function useSomDoCorte({ corteId, audioPreviewSrc, audioPreviewStartSec, audioOffsetMs = 0, onAudioOffsetChange, partes, naPrevia }: EntradaDoSom) {
  const [querOuvir, setQuerOuvir] = useState(false);
  const [estadoDoPreview, setEstadoDoPreview] = useState<EstadoLipSync>('desligado');
  const alternarOuvir = useCallback(() => setQuerOuvir((v) => !v), []);
  const ouvir = useCallback(() => setQuerOuvir(true), []);
  const pararDeOuvir = useCallback(() => setQuerOuvir(false), []);
  const [certo, setCerto] = useState(false);
  // O "Está certo" vale para o som que se ouviu: qualquer passo (botão, Ctrl+,,
  // Ctrl+., desfazer) ou outro corte desmarca. Não grava nada: o offset vai no
  // Salvar, como antes. Ajuste de estado no render, sem efeito (padrão do React).
  const [visto, setVisto] = useState({ corteId, audioOffsetMs });
  if (visto.corteId !== corteId || visto.audioOffsetMs !== audioOffsetMs) {
    setVisto({ corteId, audioOffsetMs });
    setCerto(false);
  }
  // O ajuste de uma parte também é um passo (RN-64).
  const ajusteDasPartes = JSON.stringify(partes?.lista ?? []);
  const [partesVistas, setPartesVistas] = useState(ajusteDasPartes);
  if (partesVistas !== ajusteDasPartes) {
    setPartesVistas(ajusteDasPartes);
    setCerto(false);
  }
  // Respondido, o fone desliga e o vídeo volta a ter som.
  const marcarCerto = useCallback(() => {
    setCerto(true);
    setQuerOuvir(false);
  }, []);
  const podeOuvir = !!audioPreviewSrc;
  const ouvindo = querOuvir && podeOuvir;
  const som: SomDoCorte = {
    offsetMs: audioOffsetMs,
    mudarOffset: onAudioOffsetChange,
    podeOuvir,
    ouvindo,
    estadoDoPreview,
    alternarOuvir,
    pararDeOuvir,
    certo,
    marcarCerto,
    ouvir,
    partes,
  };
  const noPlayer = {
    audioPreviewSrc,
    audioPreviewStartSec,
    audioOffsetMs,
    ouvirSincronia: ouvindo,
    onEstadoDaSincronia: setEstadoDoPreview,
    partesDaPrevia: naPrevia,
  };
  return { som, noPlayer };
}
