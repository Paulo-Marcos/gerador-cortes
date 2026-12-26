import type { ReactNode } from 'react';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { Icon, type IconName } from '@/upgrade/Icon';
import type { EtapaDaCadeia, SituacaoDaCadeia } from './api';
import {
  cadeiaVisivel,
  detalheDaCadeia,
  falhasDaCadeia,
  nomeDaEtapa,
  tituloDaCadeia,
} from './leituraDaCadeia';
import { useCadeiaDaAnalise, useRelerACadaEtapa, useRepetirACadeia } from './useCadeiaDaAnalise';

// RN-61: em que passo está a análise automática da live. Lê do backend, então aparece igual
// em qualquer aba e em qualquer momento, tenha a tela disparado a análise ou não.

const SITUACAO: Record<EtapaDaCadeia['situacao'], { icone: IconName; cor: string; dita: string }> = {
  feita: { icone: 'circle-check', cor: 'text-ok', dita: 'pronto' },
  rodando: { icone: 'loader', cor: 'text-info', dita: 'em andamento' },
  falhou: { icone: 'triangle-alert', cor: 'text-erro', dita: 'falhou' },
  pendente: { icone: 'clock', cor: 'text-fg-3', dita: 'depois' },
};

function Etapa({ etapa, cadeia }: { etapa: EtapaDaCadeia; cadeia: SituacaoDaCadeia }) {
  const { icone, cor, dita } = SITUACAO[etapa.situacao];
  const girando = etapa.situacao === 'rodando';
  return (
    <li data-etapa={etapa.etapa} className="inline-flex items-center gap-1.5 text-pequeno">
      <Icon
        name={icone}
        className={cn(cor, girando && 'animate-spin motion-reduce:animate-none')}
      />
      <span className={etapa.situacao === 'pendente' ? 'text-fg-3' : 'text-fg'}>
        {nomeDaEtapa(etapa, cadeia)}
      </span>
      <span className="sr-only">: {dita}</span>
    </li>
  );
}

export function QuadroDaCadeia({
  cadeia,
  repetindo,
  aoRepetir,
}: {
  cadeia: SituacaoDaCadeia;
  repetindo: boolean;
  aoRepetir: () => void;
}) {
  const detalhe = detalheDaCadeia(cadeia);
  return (
    <div
      role="status"
      data-parte="cadeia-da-analise"
      className="flex flex-col gap-2 rounded-cartao border border-fio bg-vidro px-4 py-3 shadow-topo"
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Icon name="brain" className={cadeia.em_curso ? 'text-info' : 'text-aviso'} />
        <span className="text-corpo font-semibold text-fg">{tituloDaCadeia(cadeia)}</span>
        <ol className="flex flex-wrap items-center gap-x-4 gap-y-1">
          {cadeia.etapas.map((etapa) => (
            <Etapa key={etapa.etapa} etapa={etapa} cadeia={cadeia} />
          ))}
        </ol>
        {detalhe ? <span className="text-pequeno text-fg-3">{detalhe}</span> : null}
        {cadeia.pode_repetir ? (
          <Button
            variant="secundario"
            size="pq"
            className="ml-auto"
            onClick={aoRepetir}
            carregando={repetindo}
            title="Roda só o que faltou. O que já deu certo não é refeito."
          >
            Repetir o que faltou
          </Button>
        ) : null}
      </div>
      {falhasDaCadeia(cadeia).map((etapa) => (
        <p key={etapa.etapa} className="text-pequeno text-fg-2 [overflow-wrap:anywhere]">
          <span className="font-semibold text-erro">{nomeDaEtapa(etapa, cadeia)}:</span>{' '}
          {etapa.motivo}
        </p>
      ))}
      {cadeia.assuntos?.situacao === 'falhou' ? (
        <p className="text-pequeno text-fg-2 [overflow-wrap:anywhere]">
          <span className="font-semibold text-erro">Assuntos:</span> {cadeia.assuntos.motivo}
        </p>
      ) : null}
    </div>
  );
}

/** `children` é o que aparece no lugar quando a cadeia não tem nada a dizer. */
export function PainelDaCadeia({
  projetoId,
  children,
}: {
  projetoId: string;
  children: ReactNode;
}) {
  const cadeia = useCadeiaDaAnalise(projetoId);
  useRelerACadaEtapa(projetoId);
  const repetir = useRepetirACadeia(projetoId);
  if (!cadeiaVisivel(cadeia)) return children;
  return (
    <QuadroDaCadeia
      cadeia={cadeia}
      repetindo={repetir.isPending}
      aoRepetir={() => repetir.mutate()}
    />
  );
}
