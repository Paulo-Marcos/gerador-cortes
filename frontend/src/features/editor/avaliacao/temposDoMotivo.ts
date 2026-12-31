import { segParaHms, segParaMmSs } from '../timeUtils';
import type { ApontamentoBruto } from './api/avaliacaoBruto';

// RN-80: o ponto do motivo nos dois lugares, com o nome que cada relógio já tem na tela.

type Porque = NonNullable<ApontamentoBruto['sem_momento_no_bruto']>;

/** Por que o motivo não tem o tempo da Pós, e o que fazer. A nota antiga se explica na lista. */
const SEM_TEMPO_NA_POS: Partial<Record<Porque, string>> = {
  removido: 'Este ponto já não está no vídeo da Pós: o trecho foi removido dele.',
  sem_tempo: 'A nota não deu um tempo deste vídeo para abrir.',
  video_desconhecido:
    'Não dá para saber onde este ponto toca no vídeo que a Pós tem. Gere o bruto de novo para ouvir.',
};

export const porqueSemTempoNaPos = ({ sem_momento_no_bruto: porque }: ApontamentoBruto) =>
  porque ? SEM_TEMPO_NA_POS[porque] : undefined;

export const tempoNaPos = ({ momento_no_bruto_seg: seg }: ApontamentoBruto) =>
  seg == null ? null : segParaMmSs(seg);

export interface PontoNaTelaDeCorte {
  /** Onde o player chega, na live. */
  chegaEm: number;
  rotulo: 'No corte' | 'No original';
  tempo: string;
  naLive: string;
}

/**
 * O ponto no relógio "No corte" da tela de corte. Antes do início do corte (que andou depois da
 * nota), esse relógio para em zero: aí vale o "No original", o outro relógio da mesma faixa.
 */
export function pontoNaTelaDeCorte(
  { live_seg, momento_na_live_seg, sem_momento_no_bruto }: ApontamentoBruto,
  inicioSeg: number | undefined,
): PontoNaTelaDeCorte | null {
  if (live_seg == null || sem_momento_no_bruto === 'sem_tempo') return null;
  const ponto = momento_na_live_seg ?? live_seg;
  const naLive = segParaHms(ponto);
  return inicioSeg !== undefined && ponto >= inicioSeg
    ? { chegaEm: live_seg, rotulo: 'No corte', tempo: segParaMmSs(ponto - inicioSeg), naLive }
    : { chegaEm: live_seg, rotulo: 'No original', tempo: naLive, naLive };
}
