// RN-56: o que a Pós diz da webcam que o app corrigiu sozinho neste bruto.
import type { Schema } from '@/shared/api';
import { cercaDe } from '@/features/editor/fase1/regrasDaParte';

export type ConferenciaDoBruto = Schema<'ConferenciaDoBruto'>;

/**
 * O "no tempo" já cumpriu o papel quando o operador valida a Pós. O que ficou fora, ou não deu
 * para conferir, espera ele tocar o trecho: sumir antes esconderia o erro do app.
 */
export function mostrarCorrecao(c: ConferenciaDoBruto | null | undefined, planoValidado: boolean): boolean {
  if (!c) return false;
  if (c.situacao === 'conferindo') return true;
  return c.situacao === 'no_tempo' ? !planoValidado : !c.visto;
}

export function dizerCorrecao({ situacao, aplicado_ms, sobra_ms, interrompida }: Pick<ConferenciaDoBruto, 'situacao' | 'aplicado_ms' | 'sobra_ms' | 'interrompida'>): string {
  // O bruto de antes não guardava quanto a webcam andou.
  const corrigi = aplicado_ms ? `Corrigi ${cercaDe(aplicado_ms)}` : 'Corrigi a webcam';
  switch (situacao) {
    case 'conferindo':
      return `Corrigi a webcam${aplicado_ms ? ` em ${cercaDe(aplicado_ms)}` : ''}. Conferindo o bruto…`;
    case 'no_tempo':
      return `${corrigi}, e o bruto ficou no tempo.`;
    case 'fora':
      return `${corrigi}, mas ainda parece ${cercaDe(sobra_ms)} fora.`;
    case 'nao_deu':
      return `${corrigi}. Não deu para conferir: ${porQueNaoDeu(interrompida)}.`;
  }
}

export const porQueNaoDeu = (interrompida: boolean) =>
  interrompida ? 'a medição não terminou' : 'pouca fala com o rosto na tela';
