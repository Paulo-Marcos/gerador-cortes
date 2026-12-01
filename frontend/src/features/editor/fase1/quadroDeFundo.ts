// D-1157 (DIRECAO §7.3, §3.6) · O palco centra o quadro sobre uma imagem PARADA do mesmo
// quadro, desfocada: nunca o vídeo ao vivo, nunca `backdrop-filter`. A imagem é capturada
// uma vez por corte num canvas pequeno, que o CSS estica e desfoca (desfocar 64 px
// ampliados é barato, como na aurora).
//
// CORS: o canvas é só exibido, nunca lido de volta (`toDataURL`, `getImageData`), e só a
// leitura esbarra num canvas "sujo". O <video> já pede `crossOrigin="anonymous"` e o backend
// responde com CORS para as origens locais (D-745); mesmo sem isso o desenho apareceria.
// O que ainda pode falhar (sem contexto 2D, `drawImage` recusado) vira 'falhou', e o palco
// fica com o fundo liso de hoje; a reprodução não passa por aqui.

export type EstadoDoQuadro = 'esperando' | 'pronto' | 'falhou';

export const LARGURA_DO_QUADRO = 64;

/** `HAVE_CURRENT_DATA`: há um quadro para desenhar. */
const TEM_QUADRO = 2;

/** O que a captura lê do <video>; o resto do elemento não interessa a ela. */
export interface VideoDoPalco extends EventTarget {
  readyState: number;
  seeking: boolean;
  videoWidth: number;
  videoHeight: number;
}

export interface TelaDoQuadro {
  width: number;
  height: number;
  getContext(tipo: '2d'): Pick<CanvasRenderingContext2D, 'drawImage'> | null;
}

/**
 * Desenha o quadro atual na tela. Espera enquanto não há quadro ou enquanto o vídeo busca o
 * início do corte: o quadro de antes da busca não é o do corte.
 */
export function capturarQuadro(video: VideoDoPalco, tela: TelaDoQuadro): EstadoDoQuadro {
  const { videoWidth: largura, videoHeight: altura } = video;
  if (video.readyState < TEM_QUADRO || video.seeking || !largura || !altura) return 'esperando';
  try {
    const ctx = tela.getContext('2d');
    if (!ctx) return 'falhou';
    tela.width = LARGURA_DO_QUADRO;
    tela.height = Math.max(1, Math.round((altura / largura) * LARGURA_DO_QUADRO));
    ctx.drawImage(video as unknown as CanvasImageSource, 0, 0, tela.width, tela.height);
    return 'pronto';
  } catch {
    return 'falhou';
  }
}

const QUANDO_HA_QUADRO = ['loadeddata', 'seeked'] as const;

/**
 * Captura assim que houver o quadro do corte e para de ouvir: uma captura por corte, nada a
 * cada `timeupdate`. Devolve quem solta os ouvintes (troca de corte, desmontagem).
 */
export function vigiarQuadroDeFundo(
  video: VideoDoPalco,
  tela: TelaDoQuadro,
  aoMudar: (estado: Exclude<EstadoDoQuadro, 'esperando'>) => void,
): () => void {
  const soltar = () => {
    for (const tipo of QUANDO_HA_QUADRO) video.removeEventListener(tipo, tentar);
    video.removeEventListener('error', falhar);
  };
  function tentar() {
    const estado = capturarQuadro(video, tela);
    if (estado === 'esperando') return;
    soltar();
    aoMudar(estado);
  }
  function falhar() {
    soltar();
    aoMudar('falhou');
  }
  for (const tipo of QUANDO_HA_QUADRO) video.addEventListener(tipo, tentar);
  video.addEventListener('error', falhar);
  tentar();
  return soltar;
}

/** A captura vale só para o corte em que foi feita; trocou o corte, volta o fundo liso. */
export function estadoDaChave(
  guardado: { chave: string; estado: EstadoDoQuadro } | null,
  chave: string,
): EstadoDoQuadro {
  return guardado?.chave === chave ? guardado.estado : 'esperando';
}
