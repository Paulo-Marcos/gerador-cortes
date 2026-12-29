// RN-88: a parte da janela do palco que vem do segundo vídeo, o que toca em `t + atraso`.
import type { Schema } from '@/shared/api';

interface Retangulo {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface ColagemNaPrevia {
  segundo: { readonly current: HTMLVideoElement | null };
  /** Em frações do quadro; ausente = a imagem toda. */
  caixa?: Schema<'CaixaDaWebcam'>;
}

/** O pedaço da caixa dentro da origem, e onde ele cai no destino; `null` = não se veem. */
export function cruzarComACaixa(
  origem: Retangulo,
  destino: Retangulo,
  caixa: Retangulo,
): { origem: Retangulo; destino: Retangulo } | null {
  const x = Math.max(origem.x, caixa.x);
  const y = Math.max(origem.y, caixa.y);
  const w = Math.min(origem.x + origem.w, caixa.x + caixa.w) - x;
  const h = Math.min(origem.y + origem.h, caixa.y + caixa.h) - y;
  if (w <= 0 || h <= 0) return null;
  const emX = destino.w / origem.w;
  const emY = destino.h / origem.h;
  return {
    origem: { x, y, w, h },
    destino: { x: destino.x + (x - origem.x) * emX, y: destino.y + (y - origem.y) * emY, w: w * emX, h: h * emY },
  };
}

/** Desenha o segundo vídeo por cima do que já está na janela, só enquanto ele vale. */
export function desenharColagem(
  ctx: CanvasRenderingContext2D,
  { origem, destino }: { origem: Retangulo; destino: Retangulo },
  { segundo: { current: segundo }, caixa }: ColagemNaPrevia,
) {
  if (!segundo || segundo.readyState < 2 || segundo.style.visibility !== 'visible') return;
  const { videoWidth: largura, videoHeight: altura } = segundo;
  const { x, y, w, h } = caixa ?? { x: 0, y: 0, w: 1, h: 1 };
  const cola = cruzarComACaixa(origem, destino, { x: x * largura, y: y * altura, w: w * largura, h: h * altura });
  if (!cola) return;
  const { origem: o, destino: d } = cola;
  ctx.drawImage(segundo, o.x, o.y, o.w, o.h, d.x, d.y, d.w, d.h);
}
