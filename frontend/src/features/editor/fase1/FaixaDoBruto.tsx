import type { ReactNode } from 'react';
import { Panel, type PanelProps } from 'react-resizable-panels';
import type { Desvio } from '@/types/models';
import { descreverOBruto } from './descreverOBruto';
import { usePisoDaLinhaDoTempo } from './pisoDaLinhaDoTempo';
import { useTamanhoDaLinhaDoTempo } from './tamanhoDaLinhaDoTempo';

// D-1094 (E4 da D-1082): abaixo da linha do tempo, o que o bruto vai ter quando
// for gerado: quanto fica, quanto sai e a sincronia do áudio. Só leitura: a
// sincronia se ajusta na pergunta do som (D-1095), e o valor aqui é o atual,
// ainda não salvo, para a faixa acompanhar o ajuste.

type CorteDaFaixa = { inicio_seg: number; fim_seg: number; desvios?: Desvio[] | null; sincronia_por_parte?: unknown[] | null };

interface Props {
  corte: CorteDaFaixa;
  audioOffsetMs: number;
}

export function FaixaDoBruto({ corte, audioOffsetMs }: Props) {
  const { fica, bruto, sai, sincronia } = descreverOBruto(corte, audioOffsetMs);
  return (
    <section
      aria-label="O bruto vai ter"
      className="mt-2 flex flex-none flex-wrap items-center gap-x-4 gap-y-1 rounded-cartao border border-fio bg-painel-solido px-3.5 py-2 text-corpo text-fg"
    >
      <h3 className="m-0 text-micro text-fg-2">O bruto vai ter</h3>
      <span>
        <strong className="font-semibold">fica {fica}</strong> de {bruto}
      </span>
      <span>{sai}</span>
      <span>{sincronia}</span>
    </section>
  );
}

/**
 * O painel da linha do tempo, com a faixa embaixo. A faixa fica fora da
 * TimelinePanel (acima do teto de tamanho), e a linha do tempo encolhe para
 * dar lugar a ela dentro do mesmo painel redimensionável, até o piso em que a
 * onda ainda aparece. O tamanho arrastado se guarda aqui, e não no grupo.
 */
export function PainelComFaixaDoBruto({
  corte,
  audioOffsetMs,
  defaultSize = 35,
  minSize = 0,
  children,
  ...painel
}: PanelProps & Props & { children: ReactNode }) {
  const [conteudoRef, piso] = usePisoDaLinhaDoTempo(minSize);
  const tamanho = useTamanhoDaLinhaDoTempo(defaultSize, piso);
  return (
    <Panel {...painel} {...tamanho} minSize={piso}>
      <div ref={conteudoRef} className="flex h-full min-h-min flex-col">
        <div className="flex-1">{children}</div>
        <FaixaDoBruto corte={corte} audioOffsetMs={audioOffsetMs} />
      </div>
    </Panel>
  );
}
