import { cn } from '@/lib/utils';
import { segParaMmSs } from '../timeUtils';

// D-1164 (E-069 H-18) · "onde estou" na linha do tempo da Pós (DIRECAO §3.1, §3.3, §7.4).
//
// D-1289: "onde estou" é neutro. A agulha e o rótulo dela vão na tinta de foco, reta e cheia: é
// instrumento de precisão, e o destaque fica para a cena que espera a sua conferência.

/** O traço no pé do bloco da cena que está sob a agulha: a "atual". */
export const TRACO_DA_CENA_ATUAL =
  'data-[atual]:after:absolute data-[atual]:after:inset-x-0 data-[atual]:after:bottom-0 data-[atual]:after:h-[3px] data-[atual]:after:bg-foco data-[atual]:after:content-[""]';

/** Onde a agulha fica, em % da duração: as bordas de 1 px da pista entram na conta (`--x` é 0 a 1). */
export const POSICAO_DA_AGULHA = 'left-[calc(85px+(100%-86px)*var(--x))]';

interface AgulhaProps {
  /** Posição da agulha, de 0 a 1. */
  fracao: number;
  tempoSeg: number;
  arrastando: boolean;
  onPointerDown: (event: React.PointerEvent<HTMLElement>) => void;
}

/** A agulha: traço claro de cima a baixo das pistas e o rótulo com o tempo no corte. */
export function AgulhaDaPos({ fracao, tempoSeg, arrastando, onPointerDown }: AgulhaProps) {
  return (
    <div
      aria-hidden
      data-testid="agulha-da-pos"
      onPointerDown={onPointerDown}
      style={{ '--x': fracao } as React.CSSProperties}
      className={cn(
        'absolute bottom-[22px] top-0 z-30 w-3 -translate-x-1/2 cursor-ew-resize',
        POSICAO_DA_AGULHA,
      )}
    >
      <span className="absolute left-1/2 top-0 w-0.5 -translate-x-1/2 bg-foco h-full" />
      <span
        className={cn(
          'num text-micro absolute left-1/2 top-0 -translate-x-1/2 whitespace-nowrap rounded-etiqueta bg-foco px-1.5 text-app',
          arrastando && 'shadow-pop',
        )}
      >
        {segParaMmSs(tempoSeg)}
      </span>
    </div>
  );
}
