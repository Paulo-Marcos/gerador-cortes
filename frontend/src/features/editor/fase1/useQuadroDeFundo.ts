import { useEffect, useState, type RefObject } from 'react';
import { estadoDaChave, vigiarQuadroDeFundo, type EstadoDoQuadro } from './quadroDeFundo';

/**
 * D-1157: captura o quadro do corte no canvas uma vez por `chave` (o corte) e diz em que pé
 * a captura está. A lógica mora em `quadroDeFundo.ts`; aqui só o ciclo de vida.
 */
export function useQuadroDeFundo(
  videoRef: RefObject<HTMLVideoElement | null>,
  telaRef: RefObject<HTMLCanvasElement | null>,
  chave: string,
): EstadoDoQuadro {
  const [guardado, setGuardado] = useState<{ chave: string; estado: EstadoDoQuadro } | null>(null);

  useEffect(() => {
    const video = videoRef.current;
    const tela = telaRef.current;
    if (!video || !tela) return;
    return vigiarQuadroDeFundo(video, tela, (estado) => setGuardado({ chave, estado }));
  }, [videoRef, telaRef, chave]);

  return estadoDaChave(guardado, chave);
}
