import type { AvaliacaoBruto } from './api/avaliacaoBruto';

// D-1344: a IA avalia DEPOIS de o bruto ficar pronto, então a tela que acabou de saber do
// bruto novo ainda tem a nota do anterior. Quem vê o bruto terminar deixa o recado no cache:
// o editor pula para a Pós nesse instante, e a espera precisa sobreviver à troca de tela.

/** A avaliação leva de segundos a poucos minutos; passou disto, falhou, e a tela desiste. */
export const LIMITE_DA_ESPERA_MS = 5 * 60_000;

export interface EsperaDaNota {
  desde: number;
}

/** O que a consulta da nota sabe: a última resposta, e quando a leitura falhou depois dela. */
export interface LeituraDaNota {
  data: AvaliacaoBruto | null | undefined;
  dataUpdatedAt: number;
  errorUpdatedAt: number;
}

/** De qual bruto é a nota, quem diz é o backend; a leitura de antes do recado não vale. */
export function notaACaminho(espera: EsperaDaNota | null | undefined, leitura: LeituraDaNota): boolean {
  if (!espera) return false;
  const { data: nota, dataUpdatedAt: lidaEm, errorUpdatedAt } = leitura;
  if (Math.max(lidaEm, errorUpdatedAt) - espera.desde > LIMITE_DA_ESPERA_MS) return false;
  return lidaEm < espera.desde || !nota || nota.do_bruto_atual === false;
}
