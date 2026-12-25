import type { PassagemComOrigem } from '@/features/editor/api/temas';
import { formatarMb } from '@/features/editor/riscarCorte';
import { normalizar } from '@/upgrade/fontesDaPaleta';

// RN-63: o que a página dos temas mostra, em que ordem, e como se volta ao ponto da live.

export type OrdemDasPassagens = 'guardadas' | 'live-recente' | 'live-antiga';

export const ORDENS: { valor: OrdemDasPassagens; rotulo: string }[] = [
  { valor: 'guardadas', rotulo: 'Guardadas por último' },
  { valor: 'live-recente', rotulo: 'Lives mais recentes' },
  { valor: 'live-antiga', rotulo: 'Lives mais antigas' },
];

export interface TemaComContagem {
  id: string;
  nome: string;
  quantas: number;
}

/** Os temas, em ordem alfabética, contados pelas passagens que a página já tem. */
export function temasDasPassagens(passagens: readonly PassagemComOrigem[]): TemaComContagem[] {
  const porId = new Map<string, TemaComContagem>();
  for (const { tema_id: id, tema: nome } of passagens) {
    porId.set(id, { id, nome, quantas: (porId.get(id)?.quantas ?? 0) + 1 });
  }
  return [...porId.values()].sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR'));
}

/** Pelo tema e pelo texto da fala ou da anotação, sem olhar caixa nem acento. */
export function filtrarPassagens(
  passagens: readonly PassagemComOrigem[],
  { temaId, busca }: { temaId: string; busca: string },
): PassagemComOrigem[] {
  const procurado = normalizar(busca);
  return passagens.filter(
    (p) =>
      (!temaId || p.tema_id === temaId) &&
      [p.fala, p.anotacao].some((texto) => normalizar(texto).includes(procurado)),
  );
}

/** "Guardadas por último" é a ordem do backend. Na mesma live, vale a ordem em que se falou. */
export function ordenarPassagens(
  passagens: readonly PassagemComOrigem[],
  ordem: OrdemDasPassagens,
): PassagemComOrigem[] {
  if (ordem === 'guardadas') return [...passagens];
  const sentido = ordem === 'live-recente' ? -1 : 1;
  return [...passagens].sort((a, b) => {
    if (a.data_da_live !== b.data_da_live) {
      // Sem data não há o que comparar: vai para o fim nas duas ordens.
      if (!a.data_da_live) return 1;
      if (!b.data_da_live) return -1;
      return a.data_da_live < b.data_da_live ? -sentido : sentido;
    }
    return a.url_da_live.localeCompare(b.url_da_live) || a.inicio_seg - b.inicio_seg;
  });
}

/** Dos segundos à vista: 00:01:20 → 00:01:40 tem de dar 0:20, e não 0:19 pelos décimos. */
export const duracaoAVista = (p: { inicio_seg: number; fim_seg: number }) =>
  Math.floor(p.fim_seg) - Math.floor(p.inicio_seg);

/** O vídeo no YouTube, já no segundo em que a passagem começa. */
export function linkNoPontoDaLive({ url_da_live, inicio_seg }: PassagemComOrigem): string {
  const url = new URL(url_da_live);
  url.searchParams.set('t', `${Math.floor(inicio_seg)}s`);
  return url.href;
}

const contar = (n: number, um: string, varios: string) => `${n} ${n === 1 ? um : varios}`;

export function resumoDaPagina(passagens: readonly PassagemComOrigem[], espacoMb = 0): string {
  if (passagens.length === 0) return 'as passagens das lives que você guarda para vídeos futuros';
  const temas = temasDasPassagens(passagens).length;
  // RN-15: só as lives já limpas têm vídeo à parte; antes disso o vídeo é o da própria live.
  const disco = espacoMb > 0 ? ` · ${formatarMb(espacoMb)} de vídeo no disco` : '';
  return `${contar(passagens.length, 'passagem guardada', 'passagens guardadas')} em ${contar(temas, 'tema', 'temas')}${disco}`;
}
