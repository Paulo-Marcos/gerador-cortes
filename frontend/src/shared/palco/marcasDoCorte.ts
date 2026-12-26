import { createContext } from 'react';
import type { MarcasDoCorte } from '@video-renderer/public-api';

// D-1343 (RN-79): Fire e Leitura do corte em foco, que dão a cor do palco limpo.
// Contexto à parte do palco: o modal desenha um palco em rascunho, mas a cor é
// sempre a do corte. Fora de um corte (a tela de Canais) vale o normal.
export const MarcasDoCorteContext = createContext<MarcasDoCorte | undefined>(undefined);

/** As marcas do corte como o renderer as recebe (`is_leitura` é 0/1 no banco). */
export function marcasDoCorte(corte: { is_fire?: unknown; is_leitura?: unknown } | undefined): MarcasDoCorte | undefined {
  return corte && { fire: Boolean(corte.is_fire), leitura: Boolean(corte.is_leitura) };
}
