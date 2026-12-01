import { useRef, type ReactNode, type RefObject } from 'react';
import { useQuadroDeFundo } from './useQuadroDeFundo';

/**
 * D-1157 (DIRECAO §7.3): a área do palco. O quadro (children) fica centrado sobre o próprio
 * quadro desfocado, PARADO: um canvas de 64 px capturado uma vez por corte, esticado e
 * desfocado por `filter` no próprio canvas. Nada de `backdrop-filter` nem de desfocar o vídeo
 * tocando (§3.6). O canvas nasce apagado e só acende com a captura pronta: antes dela, ou se
 * ela falhar, o fundo é o liso de sempre.
 */
export function PalcoSobreOQuadro({
  videoRef,
  chave,
  children,
}: {
  videoRef: RefObject<HTMLVideoElement | null>;
  /** O vídeo do corte, nunca o rascunho de início e fim: "Início aqui" e Ctrl+Z não
   *  recapturam. Trocar de corte recria a tela (UmaTelaPorCorte, D-1033). */
  chave: string;
  children: ReactNode;
}) {
  const telaRef = useRef<HTMLCanvasElement>(null);
  const estado = useQuadroDeFundo(videoRef, telaRef, chave);
  return (
    <div className="relative grid min-h-[220px] min-w-0 flex-1 place-items-center">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 overflow-hidden rounded-cartao"
      >
        <canvas
          ref={telaRef}
          data-pronto={estado === 'pronto' ? '' : undefined}
          className="size-full scale-110 transform-gpu object-cover opacity-0 blur-2xl brightness-50 transition-opacity duration-200 motion-reduce:transition-none data-[pronto]:opacity-100"
        />
      </div>
      {children}
    </div>
  );
}
