// RN-70: a curva do vídeo e a do canal, com o tempo do vídeo no eixo. SVG próprio: são
// duas linhas, e não valem uma biblioteca de gráficos.
import { useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent } from 'react';
import { cn } from '@/lib/utils';
import { formatarSeg } from './analisesFormat';
import type { LeituraDaCurva, MarcaDaCurva } from './api';
import {
  emPorcento,
  falarDoTrecho,
  PLANO,
  pontoSob,
  topoDoGrafico,
  tracar,
  trechoDoPonto,
  xDoPonto,
  yDoValor,
} from './curvaDeRetencao';

const QUARTOS = [0, 0.25, 0.5, 0.75, 1];
const ALTURAS = [0, 0.25, 0.5, 0.75, 1];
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

interface Props {
  leitura: LeituraDaCurva;
  duracaoSeg: number;
}

export function GraficoDaCurva({ leitura, duracaoSeg }: Props) {
  const { pontos } = leitura;
  const normal = leitura.normal.pontos;
  const [lido, setLido] = useState<number | null>(null);
  const focado = useRef(false);
  const topo = topoDoGrafico(pontos, normal ?? []);

  const apontar = (e: PointerEvent<HTMLDivElement>) => {
    const { left, width } = e.currentTarget.getBoundingClientRect();
    setLido(pontoSob((e.clientX - left) / width, pontos.length));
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
    setLido(Math.min(pontos.length - 1, Math.max(0, (lido ?? 0) + passo)));
  };
  const falar = (i: number) =>
    `${trechoDoPonto(i, pontos.length, duracaoSeg)}: ${emPorcento(pontos[i])} neste vídeo` +
    (normal ? `, ${emPorcento(normal[i])} no normal do canal` : '');

  return (
    <figure className="grid gap-2">
      <figcaption className="flex min-h-5 flex-wrap items-center justify-between gap-x-5 gap-y-1 text-pequeno text-fg-2">
        <span className="flex flex-wrap gap-x-4 gap-y-1">
          <Chave rotulo="Este vídeo" className="text-info" />
          {normal && <Chave rotulo="Normal do canal" className="text-fg-3" tracejada />}
          {leitura.quedas.length > 0 && <Faixa rotulo="Queda" className="bg-erro/20" />}
          {leitura.seguram.length > 0 && <Faixa rotulo="Segura" className="bg-ok/20" />}
        </span>
        <span className={cn(lido !== null && 'num')}>{lido === null ? 'Passe pelo gráfico para ler cada ponto.' : falar(lido)}</span>
      </figcaption>
      <div className="grid grid-cols-[auto_1fr] gap-x-2">
        <div aria-hidden className="relative h-[260px] w-10 text-right text-pequeno text-fg-3">
          {ALTURAS.map((parte) => (
            <span
              key={parte}
              className="num absolute right-0 top-[var(--topo)] -translate-y-1/2"
              style={{ '--topo': `${(1 - parte) * 100}%` } as CSSProperties}
            >
              {emPorcento(parte * topo)}
            </span>
          ))}
        </div>
        <div
          role="slider"
          tabIndex={0}
          aria-label="Ponto do vídeo"
          aria-valuemin={1}
          aria-valuemax={pontos.length}
          aria-valuenow={(lido ?? 0) + 1}
          aria-valuetext={falar(lido ?? 0)}
          onPointerMove={apontar}
          onPointerDown={apontar}
          onPointerLeave={sair}
          onKeyDown={andar}
          onFocus={() => focar(true)}
          onBlur={() => focar(false)}
          className="touch-pan-y rounded-etiqueta focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco"
        >
          <svg
            viewBox={`0 0 ${PLANO.largura} ${PLANO.altura}`}
            preserveAspectRatio="none"
            className="block h-[260px] w-full overflow-visible"
            aria-hidden
          >
            <Trechos marcas={leitura.quedas} duracaoSeg={duracaoSeg} className="fill-erro/15" />
            <Trechos marcas={leitura.seguram} duracaoSeg={duracaoSeg} className="fill-ok/15" />
            {ALTURAS.map((parte) => (
              <line
                key={parte}
                x2={PLANO.largura}
                y1={PLANO.altura * parte}
                y2={PLANO.altura * parte}
                className="stroke-fio"
                vectorEffect="non-scaling-stroke"
              />
            ))}
            {normal && <Curva d={tracar(normal, topo)} className="stroke-fg-3" tracejada />}
            <Curva d={tracar(pontos, topo)} className="stroke-info" />
            {lido !== null && <Mira x={xDoPonto(lido, pontos.length)} y={yDoValor(pontos[lido], topo)} />}
          </svg>
        </div>
        <span />
        <div aria-hidden className="mt-1.5 flex justify-between text-pequeno text-fg-3">
          {QUARTOS.map((parte) => (
            <span key={parte} className="num">
              {formatarSeg(parte * duracaoSeg)}
            </span>
          ))}
        </div>
      </div>
    </figure>
  );
}

function Curva({ d, className, tracejada }: { d: string; className: string; tracejada?: boolean }) {
  return (
    <path
      d={d}
      fill="none"
      className={className}
      strokeWidth={2}
      strokeLinejoin="round"
      strokeDasharray={tracejada ? '6 4' : undefined}
      vectorEffect="non-scaling-stroke"
    />
  );
}

/** O ponto é um traço de comprimento zero: o SVG estica com a janela, e um círculo viraria oval. */
function Mira({ x, y }: { x: number; y: number }) {
  return (
    <>
      <line x1={x} x2={x} y2={PLANO.altura} className="stroke-fg-3" vectorEffect="non-scaling-stroke" />
      <path d={`M${x} ${y}h0`} className="stroke-info" strokeWidth={9} strokeLinecap="round" vectorEffect="non-scaling-stroke" />
    </>
  );
}

function Trechos({ marcas, duracaoSeg, className }: { marcas: MarcaDaCurva[]; duracaoSeg: number; className: string }) {
  const x = (seg: number) => (seg / duracaoSeg) * PLANO.largura;
  return marcas.map((m) => (
    <rect
      key={falarDoTrecho(m)}
      x={x(m.inicio_seg)}
      width={x(m.fim_seg - m.inicio_seg)}
      height={PLANO.altura}
      className={className}
    />
  ));
}

function Chave({ rotulo, className, tracejada }: { rotulo: string; className: string; tracejada?: boolean }) {
  return (
    <span className="flex items-center gap-1.5">
      <span
        aria-hidden
        className={cn('w-5 border-t-2 border-current', tracejada && 'border-dashed', className)}
      />
      {rotulo}
    </span>
  );
}

function Faixa({ rotulo, className }: { rotulo: string; className: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <span aria-hidden className={cn('h-3 w-3', className)} />
      {rotulo}
    </span>
  );
}
