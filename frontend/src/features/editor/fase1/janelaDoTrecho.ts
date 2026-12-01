import { hmsParaSeg } from '../timeUtils';
import type { Desvio } from '@/types/models';

// D-1238: a janela de um trecho em segundos, num módulo só dela. Ela é a base de
// quase todo o resto da fase 1 (legenda, agulha, classe do trecho); morando na
// legenda, a legenda não podia perguntar à agulha qual trecho nomear sem fechar
// um ciclo de imports.

export interface JanelaDoTrecho {
  inicio: number;
  fim: number;
}

/**
 * Os segundos de início e fim do desvio.
 *
 * Existe para o resto do módulo não repetir a conversão de `hms`, que é o tipo
 * de detalhe que se escreve certo nove vezes e errado na décima.
 */
export function janelaDo(desvio: Desvio): JanelaDoTrecho {
  return { inicio: hmsParaSeg(desvio.inicio_hms), fim: hmsParaSeg(desvio.fim_hms) };
}
