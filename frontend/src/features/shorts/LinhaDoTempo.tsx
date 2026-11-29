import { useCallback, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react';
import { cn } from '@/lib/utils';
import { OndaDoBruto } from './OndaDoBruto';
import {
  arrastar,
  diferenca,
  foraDaFaixaRecomendada,
  posicaoPct,
  segundoNoPonteiro,
  type Borda,
  type Bordas,
  mmss,
} from './linhaDoTempoShort';
import type { ShortSugerido } from './shortsApi';
import type { CSSProperties } from 'react';

// D-478: o bruto inteiro numa faixa, com o candidato em foco recortável no
// arraste.
//
// Não reusa o `TimelinePanel` do editor de propósito: aquele tem 1480 linhas,
// carrega WaveSurfer, desenha desvios e regiões, e está travado por duas
// features (f024, f061). Trazer tudo isso para cá seria pagar um preço alto
// por um décimo do que ele faz — e mexer num arquivo travado por causa de
// outra tela.
//
// O que esta faixa precisa responder, e o `TimelinePanel` não responderia
// melhor: onde os candidatos caem na live, quanto sobra entre eles, e onde
// exatamente começam e terminam.

interface Props {
  /** D-541: os picos do bruto. Vazio = régua lisa, como era antes. */
  picos?: readonly number[];
  /** Duração do bruto — a régua inteira. */
  duracaoSeg: number;
  /** Todos os candidatos, para o operador ver a distribuição. */
  shorts: ShortSugerido[];
  /** O que está sendo curado agora; só ele tem alças. */
  emFoco: ShortSugerido | undefined;
  /** Onde o player está, para o cursor acompanhar. */
  tempoAtual: number;
  onSeek: (segundos: number) => void;
  onBordas: (shortId: string, bordas: Partial<Bordas>) => void;
}


export function LinhaDoTempo({
  duracaoSeg,
  shorts,
  emFoco,
  tempoAtual,
  picos = [],
  onSeek,
  onBordas,
}: Props) {
  const faixa = useRef<HTMLDivElement>(null);
  // Enquanto arrasta, a faixa desenha ESTE valor em vez do que veio do
  // servidor: sem isso a alça só se moveria depois do PATCH, e o arraste
  // pareceria travado.
  const [arrastando, setArrastando] = useState<{ borda: Borda; bordas: Bordas } | null>(null);

  const segundoDoEvento = useCallback(
    (clientX: number) => {
      const rect = faixa.current?.getBoundingClientRect();
      if (!rect) return 0;
      return segundoNoPonteiro(clientX, rect, duracaoSeg);
    },
    [duracaoSeg],
  );

  const pegarAlca = (borda: Borda) => (evento: ReactPointerEvent<HTMLButtonElement>) => {
    if (!emFoco) return;
    evento.preventDefault();
    evento.stopPropagation();
    evento.currentTarget.setPointerCapture(evento.pointerId);
    setArrastando({ borda, bordas: { inicio: emFoco.inicio_seg, fim: emFoco.fim_seg } });
  };

  const moverAlca = (evento: ReactPointerEvent<HTMLButtonElement>) => {
    if (!arrastando) return;
    const bordas = arrastar(
      arrastando.bordas,
      arrastando.borda,
      segundoDoEvento(evento.clientX),
      duracaoSeg,
    );
    setArrastando({ ...arrastando, bordas });
  };

  // O PATCH sai UMA vez, aqui — não a cada movimento. Sessenta escritas por
  // segundo entupiriam a fila e ainda deixariam a última chegar fora de ordem.
  const soltarAlca = (evento: ReactPointerEvent<HTMLButtonElement>) => {
    if (!arrastando || !emFoco) return;
    evento.currentTarget.releasePointerCapture(evento.pointerId);
    const mudou = diferenca({ inicio: emFoco.inicio_seg, fim: emFoco.fim_seg }, arrastando.bordas);
    if (mudou) onBordas(emFoco.id, mudou);
    // Leva o player para a borda que acabou de mudar: o operador quer conferir
    // o que fez, e ir até lá sozinho seria trabalho que a tela já sabe fazer.
    onSeek(arrastando.borda === 'inicio' ? arrastando.bordas.inicio : arrastando.bordas.fim);
    setArrastando(null);
  };

  const bordasVisiveis: Bordas | null = arrastando
    ? arrastando.bordas
    : emFoco
      ? { inicio: emFoco.inicio_seg, fim: emFoco.fim_seg }
      : null;

  const duracaoEmFoco = bordasVisiveis ? bordasVisiveis.fim - bordasVisiveis.inicio : 0;
  const alerta = bordasVisiveis !== null && foraDaFaixaRecomendada(duracaoEmFoco);
  const pctInicio = bordasVisiveis ? posicaoPct(bordasVisiveis.inicio, duracaoSeg) : 0;

  return (
    <div className="flex-none select-none">
      <div className="mb-1 flex items-center gap-2 font-code text-micro tabular-nums text-fg-2">
        <span>00:00</span>
        <div className="flex-1" />
        {bordasVisiveis && (
          <span className={cn(alerta && 'font-bold text-aviso')}>
            {mmss(bordasVisiveis.inicio)} → {mmss(bordasVisiveis.fim)} ·{' '}
            {Math.round(duracaoEmFoco)}s
            {alerta && ' · fora de 15-90s'}
          </span>
        )}
        <div className="flex-1" />
        <span>{mmss(duracaoSeg)}</span>
      </div>

      {/* Clicar na régua navega o player: é a ação mais frequente aqui, e
          exigir que ela passe por um botão seria esconder o óbvio. */}
      <div
        ref={faixa}
        role="presentation"
        onPointerDown={(e) => onSeek(segundoDoEvento(e.clientX))}
        className="relative h-20 w-full cursor-pointer overflow-hidden rounded-ladrilho bg-poco text-fg-2"
      >
        {/* A onda vem PRIMEIRO na ordem de pintura: ela é o fundo sobre o qual
            os trechos são marcados, do mesmo jeito que na tela do bruto. A
            altura subiu de 44 para 80px porque um envelope de 44px é um
            borrão — e o ponto de ter a onda é enxergar a pausa entre frases. */}
        <OndaDoBruto picos={picos} />
        {/* Os outros candidatos, apagados: mostram a distribuição sem competir
            com quem está sendo curado. */}
        {shorts.map((short) => {
          if (short.id === emFoco?.id) return null;
          const esquerda = posicaoPct(short.inicio_seg, duracaoSeg);
          const larg = Math.max(0.4, posicaoPct(short.fim_seg, duracaoSeg) - esquerda);
          return (
            <div
              key={short.id}
              title={`${short.titulo} · ${mmss(short.inicio_seg)}`}
              // D-541: região TRANSLÚCIDA de altura cheia, como os trechos a
              // remover do editor. O bloco opaco de antes tapava a onda
              // justamente onde ela mais importa — dentro do trecho.
              className={cn(
                'absolute inset-y-0 left-[var(--esq)] w-[var(--larg)] border-x border-fio-2 bg-fio',
                short.status === 'rejeitado' && 'opacity-40',
              )}
              style={{ '--esq': `${esquerda}%`, '--larg': `${larg}%` } as CSSProperties}
            />
          );
        })}

        {bordasVisiveis && (
          <div
            className={cn(
              'absolute inset-y-0 left-[var(--esq)] w-[var(--larg)] rounded-etiqueta border-2 bg-iris-suave',
              alerta ? 'border-aviso' : 'border-iris',
            )}
            style={{ '--esq': `${pctInicio}%`, '--larg': `${Math.max(0.6, posicaoPct(bordasVisiveis.fim, duracaoSeg) - pctInicio)}%` } as CSSProperties}
          />
        )}

        {bordasVisiveis && emFoco && (
          <>
            <Alca
              rotulo="Arrastar o inicio do short"
              pct={posicaoPct(bordasVisiveis.inicio, duracaoSeg)}
              ativa={arrastando?.borda === 'inicio'}
              onPointerDown={pegarAlca('inicio')}
              onPointerMove={moverAlca}
              onPointerUp={soltarAlca}
            />
            <Alca
              rotulo="Arrastar o fim do short"
              pct={posicaoPct(bordasVisiveis.fim, duracaoSeg)}
              ativa={arrastando?.borda === 'fim'}
              onPointerDown={pegarAlca('fim')}
              onPointerMove={moverAlca}
              onPointerUp={soltarAlca}
            />
          </>
        )}

        {/* O cursor do player, por cima de tudo — é a única coisa que se move
            sozinha, e precisa ser lida sobre qualquer fundo. */}
        <div
          className="pointer-events-none absolute inset-y-0 left-[var(--pos)] w-px bg-white mix-blend-difference"
          style={{ '--pos': `${posicaoPct(tempoAtual, duracaoSeg)}%` } as CSSProperties}
          aria-hidden
        />
      </div>
    </div>
  );
}

/** Alça de borda: alvo largo, traço fino. O dedo precisa do primeiro, o olho do segundo. */
function Alca({
  rotulo,
  pct,
  ativa,
  onPointerDown,
  onPointerMove,
  onPointerUp,
}: {
  rotulo: string;
  pct: number;
  ativa: boolean;
  onPointerDown: (e: ReactPointerEvent<HTMLButtonElement>) => void;
  onPointerMove: (e: ReactPointerEvent<HTMLButtonElement>) => void;
  onPointerUp: (e: ReactPointerEvent<HTMLButtonElement>) => void;
}) {
  return (
    <button
      type="button"
      aria-label={rotulo}
      title={rotulo}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
      className="absolute inset-y-0 w-4 -translate-x-1/2 left-[var(--pos)] cursor-ew-resize touch-none bg-transparent"
      style={{ '--pos': `${pct}%` } as CSSProperties}
    >
      <span
        className={cn(
          'pointer-events-none absolute inset-y-0 left-1/2 w-[3px] -translate-x-1/2 rounded-full transition-colors',
          ativa ? 'bg-white' : 'bg-iris',
        )}
      />
    </button>
  );
}
