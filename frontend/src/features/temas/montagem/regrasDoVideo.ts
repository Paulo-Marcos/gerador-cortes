import type { Montagem } from './montagensApi';

const lista = new Intl.ListFormat('pt-BR', { type: 'conjunction' });

export const emGb = (bytes: number) =>
  `${(bytes / 1_000_000_000).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} GB`;

/** RN-69: o que impede de gerar agora, dito antes do clique; `null` quando nada impede. */
export function faltaParaGerar(montagem: Montagem, ids: string[]): string | null {
  const semVideo = ids.filter((id) => montagem.sem_video.includes(id)).length;
  if (semVideo === 1) return 'Falta o vídeo de uma passagem, marcada abaixo. Baixe a live de novo ou tire a passagem.';
  if (semVideo > 1)
    return `Falta o vídeo de ${semVideo} passagens, marcadas abaixo. Baixe as lives de novo ou tire as passagens.`;
  if (montagem.falta_espaco)
    return `Falta espaço no disco: a montagem pede ${emGb(montagem.espaco_preciso)} livres. Limpe a mídia de alguma live.`;
  return null;
}

/** As passagens de live com a webcam ou a tela em outro lugar da imagem, pela posição na lista. */
export function passagensComOutroLayout(destoam: string[] | undefined, ids: string[]): string | null {
  const posicoes = ids.flatMap((id, i) => (destoam?.includes(id) ? [String(i + 1)] : []));
  if (posicoes.length === 0) return null;
  const quais =
    posicoes.length === 1 ? `A passagem ${posicoes[0]} é de uma live` : `As passagens ${lista.format(posicoes)} são de lives`;
  return `${quais} com outro layout. O vídeo usa o do canal, e o recorte da webcam ou da tela pode sair fora do lugar nelas: confira na Pós.`;
}
