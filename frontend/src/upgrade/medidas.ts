// ─────────────────────────────────────────────────────────────────
// D-599 · Os limiares de largura da casca, num lugar só.
//
// RODADA 2 · antes havia dois números para a mesma decisão: a casca
// media `min-width: 1241px` em JS e o CSS escondia `.ctx` em
// `max-width: 1240px`. Dois lugares, um dia discordariam — e o sintoma
// seria a lista de cortes sumindo dos dois lugares ao mesmo tempo.
//
// Agora o JS manda (o `upgrade.css`, que guardava o limiar das colunas `.two`
// e `.two-b`, saiu na D-1191).
// ─────────────────────────────────────────────────────────────────

import { useEffect, useState } from 'react';

/** A partir daqui cabem trilho + coluna de contexto + miolo. */
export const CONTEXTO_MIN_PX = 1241;

/** D-868: a partir daqui a barra da linha do corte tem coluna própria;
 *  abaixo, ela desce para baixo do título — a coluna de 190 px tirava o
 *  espaço do título, que a 1024 px chegava a 0 (medido na pr-audit). Era 1200,
 *  onde sobravam 86 px para o título e o intervalo do corte; a 1280 são 166. */
export const BARRA_EM_COLUNA_MIN_PX = 1280;

/** Abaixo daqui a busca da barra superior vira só o ícone: a trilha e o
 *  seletor valem mais que o rótulo "Buscar live, tela ou ação…". */
export const BUSCA_LARGA_MIN_PX = 1200;

/** Teto do seletor de corte na barra superior. Sem ele o botão crescia com o
 *  título do corte: 442 px de 888 na Bancada a 1100 px (D-877). */
export const SELETOR_MAX_PX = 240;

/** Abaixo daqui a trilha está espremida demais para dizer "onde estou", e a
 *  barra cede a próxima peça (D-877). Antes ela ia a 0 px sem ninguém ceder. */
export const TRILHA_MIN_PX = 160;

/**
 * `true` enquanto a janela tiver ao menos `px` de largura.
 *
 * Relê a consulta em vez de confiar no valor do evento: o `change` do
 * matchMedia é o caminho normal e o `resize` é o reforço — medido em
 * 16/09/2026, redimensionar por emulação de viewport não disparava o
 * `change`, e a casca ficava decidindo pela largura errada.
 */
export function useJanelaMin(px: number): boolean {
  const consulta = `(min-width: ${px}px)`;
  const [cabe, setCabe] = useState(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return true;
    return window.matchMedia(consulta).matches;
  });

  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return;
    const mq = window.matchMedia(consulta);
    const reler = () => setCabe(mq.matches);
    mq.addEventListener('change', reler);
    window.addEventListener('resize', reler);
    reler();
    return () => {
      mq.removeEventListener('change', reler);
      window.removeEventListener('resize', reler);
    };
  }, [consulta]);

  return cabe;
}
