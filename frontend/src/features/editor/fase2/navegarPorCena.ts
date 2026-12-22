import { useMemo } from 'react';
import type { CenaRemotion } from '@/types/models';
import { useShortcuts } from '@/shared/atalhos/shortcuts';
import { shortcutFromRegistry } from '@/shared/atalhos/shortcutsRegistry';
import type { RelogioDoPlayer } from './relogioDoPlayer';

// Issue 563: avaliar a Pós cena a cena, sem caçar o bloco na linha do tempo.

const FPS = 30;
/** O player anda de quadro em quadro: a menos disto do começo, a agulha já está na cena. */
const MEIO_QUADRO_SEG = 0.5 / FPS;
/** Passado este tanto da cena, "anterior" volta ao começo dela; antes disso, vai à cena de trás. */
const FOLGA_DO_ANTERIOR_SEG = 1;

type Direcao = 'anterior' | 'proxima';

/** O primeiro quadro DENTRO da cena. No instante exato da emenda ainda vale a cena que acaba ali. */
const primeiroQuadroDe = (inicioSeg: number) => (Math.floor(inicioSeg * FPS) + 1) / FPS;

/**
 * Para onde a agulha vai, em segundos; `null` quando não há cena naquela direção.
 * Cena que começa depois do fim do corte não conta: no vídeo ela não existe.
 */
export function tempoDaCenaVizinha(
  cenas: Pick<CenaRemotion, 'inicio'>[],
  agoraSeg: number,
  duracaoSeg: number,
  direcao: Direcao,
): number | null {
  const inicios = cenas.map((c) => c.inicio).filter((i) => i < duracaoSeg).sort((a, b) => a - b);
  if (direcao === 'proxima') {
    const daFrente = inicios.find((i) => i > agoraSeg + MEIO_QUADRO_SEG);
    return daFrente === undefined ? null : primeiroQuadroDe(daFrente);
  }
  // Por quadro, e sem repetir: duas cenas que começam no mesmo quadro são uma parada só.
  const paradas = [...new Set(inicios.map(primeiroQuadroDe))].filter((q) => q <= agoraSeg + MEIO_QUADRO_SEG);
  const daAtual = paradas.at(-1);
  if (daAtual === undefined) return null;
  return agoraSeg - daAtual > FOLGA_DO_ANTERIOR_SEG ? daAtual : (paradas.at(-2) ?? daAtual);
}

export interface NavegacaoPorCena {
  temCenas: boolean;
  irPara: (direcao: Direcao) => void;
}

/** Os botões do transporte e os atalhos Shift+← / Shift+→ são a mesma ação. */
export function useNavegarPorCena(
  cenas: CenaRemotion[],
  relogio: RelogioDoPlayer,
  duracaoSeg: number,
  onSeek: (seg: number) => void,
): NavegacaoPorCena {
  const navegacao = useMemo<NavegacaoPorCena>(
    () => ({
      temCenas: cenas.length > 0,
      irPara: (direcao) => {
        const alvo = tempoDaCenaVizinha(cenas, relogio.agora(), duracaoSeg, direcao);
        if (alvo !== null) onSeek(alvo);
      },
    }),
    [cenas, relogio, duracaoSeg, onSeek],
  );
  const atalhos = useMemo(
    () => [
      shortcutFromRegistry('pos.cenaAnterior', () => navegacao.irPara('anterior')),
      shortcutFromRegistry('pos.proximaCena', () => navegacao.irPara('proxima')),
    ],
    [navegacao],
  );
  useShortcuts(atalhos);
  return navegacao;
}
