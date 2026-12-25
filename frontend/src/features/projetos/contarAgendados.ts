import type { Projeto } from '@/types/models';

/**
 * Quantos cortes da live estão no YouTube com a data ainda por vir. O backend conta os enviados
 * (`total_publicados`) e os que já se podem ver (`total_publicos`) e só preenche a próxima
 * publicação quando há um agendamento no futuro: sem ela, a diferença seria outra coisa.
 */
export function contarAgendados(
  projeto: Pick<Projeto, 'total_publicados' | 'total_publicos' | 'proxima_publicacao'>,
): number {
  if (!projeto.proxima_publicacao) return 0;
  return Math.max(0, projeto.total_publicados - projeto.total_publicos);
}
