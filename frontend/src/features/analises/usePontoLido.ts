// RN-70: qual ponto da curva está sendo lido, pelo mouse, pelo toque ou pelas setas.
import { useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { pontoSob } from './curvaDeRetencao';

const PASSO_DA_TECLA: Record<string, number> = {
  ArrowRight: 1,
  ArrowUp: 1,
  ArrowLeft: -1,
  ArrowDown: -1,
  PageUp: 10,
  PageDown: -10,
  Home: -Infinity,
  End: Infinity,
};

export function usePontoLido(total: number) {
  const [lido, setLido] = useState<number | null>(null);
  const focado = useRef(false);

  const apontar = (e: PointerEvent<HTMLDivElement>) => {
    const { left, width } = e.currentTarget.getBoundingClientRect();
    setLido(pontoSob((e.clientX - left) / width, total));
  };
  // No toque, soltar o dedo também é "sair", e o ponto tocado tem de ficar na tela.
  const sair = (e: PointerEvent<HTMLDivElement>) => {
    if (e.pointerType === 'mouse' && !focado.current) setLido(null);
  };
  const focar = (agora: boolean) => {
    focado.current = agora;
    setLido((i) => (agora ? (i ?? 0) : null));
  };
  const andar = (e: KeyboardEvent<HTMLDivElement>) => {
    const passo = PASSO_DA_TECLA[e.key];
    if (passo === undefined) return;
    e.preventDefault();
    setLido(Math.min(total - 1, Math.max(0, (lido ?? 0) + passo)));
  };

  return {
    lido,
    gestos: {
      onPointerMove: apontar,
      onPointerDown: apontar,
      onPointerLeave: sair,
      onKeyDown: andar,
      onFocus: () => focar(true),
      onBlur: () => focar(false),
    },
  };
}
