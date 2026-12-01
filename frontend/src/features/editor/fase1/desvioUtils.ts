import { hmsParaSeg } from '../timeUtils';
import type { Desvio } from '@/types/models';
import { trechoSobAgulha } from './agulhaDaOnda';
import { blocoQueSaiEm } from './avisoDoTrecho';

/**
 * O salto do "sem cortes": o trecho sob `time` e para onde o vídeo pula, ou `null`.
 *
 * D-1238: `desvio` é o trecho sob a agulha, o mesmo do contorno e da legenda. `endSec`
 * é o fim do BLOCO que sai, os trechos que se tocam fundidos, porque é onde o render
 * volta (`mesclar_desvios_sobrepostos` junta os sobrepostos e os que se encostam).
 * Pular para o fim do primeiro trecho da lista caía, com o de dentro listado antes,
 * dentro do de fora, e tocava o que vai ser cortado até o próximo `timeupdate`.
 */
export function findDesvioAtTime(
  desvios: Desvio[],
  time: number,
): { desvio: Desvio; endSec: number } | null {
  const indice = trechoSobAgulha(desvios, time);
  const bloco = blocoQueSaiEm(desvios, time);
  if (indice < 0 || !bloco) return null;
  return { desvio: desvios[indice], endSec: bloco.fim };
}

/** Ordena desvios por tempo de início (não muta o array original). */
export function sortDesviosCronologicamente(desvios: Desvio[]): Desvio[] {
  return [...desvios].sort((a, b) => hmsParaSeg(a.inicio_hms) - hmsParaSeg(b.inicio_hms));
}

/** Retorna o índice (no array original) do desvio mais próximo ao `time` clicado.
 *  Prefere um desvio que contenha o tempo; caso contrário, o de menor distância. */
export function selectDesvioIdxByTime(desvios: Desvio[], time: number): number {
  if (desvios.length === 0) return -1;
  let best = -1;
  let bestDist = Infinity;
  for (let i = 0; i < desvios.length; i++) {
    const s = hmsParaSeg(desvios[i].inicio_hms);
    const e = hmsParaSeg(desvios[i].fim_hms);
    if (time >= s && time <= e) return i;
    const dist = Math.min(Math.abs(time - s), Math.abs(time - e));
    if (dist < bestDist) {
      bestDist = dist;
      best = i;
    }
  }
  return best;
}
