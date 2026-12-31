import { useId, useState, type RefObject } from 'react';
import { useQuery, type UseQueryResult } from '@tanstack/react-query';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { chaveDoParecer, sincroniaPorParteApi } from '@/features/editor/api/sincroniaPorParte';
import type { PlayerHandle } from '@/features/editor/fase1/PlayerPanel';
import { abrirAbaDeLayout } from '@/features/editor/fase2/useAbaDireita';
import { Icon } from '@/upgrade/Icon';
import type { Corte } from '@/types/models';
import { AcoesDaSincronia } from './AcoesDaSincronia';
import { CorrecaoDoBruto } from './CorrecaoDoBruto';
import { dizerParecer, type ParecerDaSincronia as ParecerLido } from './dizerParecer';
import { esperarAMedicao } from './useMedirBruto';

const ICONE = {
  espera: { nome: 'loader', cor: 'text-fg-3 animate-spin motion-reduce:animate-none' },
  ok: { nome: 'circle-check', cor: 'text-ok' },
  neutro: { nome: 'info', cor: 'text-fg-3' },
  aviso: { nome: 'triangle-alert', cor: 'text-aviso' },
} as const;

interface Props {
  projetoId: string;
  corte: Pick<Corte, 'id' | 'cenas_validadas'>;
  /** O bruto pronto traz outro parecer. */
  statusDoBruto?: string;
  playerRef: RefObject<PlayerHandle | null>;
  /** Ausente quando não há bruto que se regere daqui. */
  onRegerarBruto?: () => void;
}

/**
 * RN-56: o que o app concluiu da sincronia deste bruto, sempre no mesmo lugar. A correção que
 * espera o operador vem em destaque; fora isso, uma linha discreta, que não some.
 */
export function ParecerDaSincronia(props: Props) {
  const { projetoId, corte, statusDoBruto, playerRef } = props;
  const parecer = useQuery({
    queryKey: [...chaveDoParecer(corte.id), statusDoBruto] as const,
    queryFn: () => sincroniaPorParteApi.parecer(corte.id),
    // O acerto à mão muda na tela de corte: a volta tem de vê-lo. O layout, quem salva avisa.
    refetchOnMount: 'always',
    refetchInterval: (consulta) => esperarAMedicao(consulta.state.data?.medicao?.situacao),
  });
  const linha = <LinhaDoParecer {...props} parecer={parecer} />;
  // O aviso da correção fala do bruto sem o acerto à mão que veio depois.
  if (parecer.data?.base === 'a_mao_pendente') return linha;
  return (
    <CorrecaoDoBruto
      projetoId={projetoId}
      corte={corte}
      statusDoBruto={statusDoBruto}
      playerRef={playerRef}
      semAviso={linha}
    />
  );
}

interface PropsDaLinha extends Props {
  parecer: Pick<UseQueryResult<ParecerLido | null>, 'data' | 'isError' | 'refetch'>;
}

function LinhaDoParecer({ projetoId, corte, parecer, playerRef, onRegerarBruto }: PropsDaLinha) {
  const { data, isError, refetch } = parecer;
  const [aberto, setAberto] = useState(false);
  const acoesId = useId();

  if (isError && !data) {
    return (
      <Linha>
        <p role="status" className="m-0">Não consegui ler a sincronia deste bruto.</p>
        <LinkDeAcao className="text-pequeno" onClick={() => void refetch()}>Tentar de novo</LinkDeAcao>
      </Linha>
    );
  }
  if (!data) return null;

  const { texto, tom, pedeDecisao, regerar, conferirLayout } = dizerParecer(data);
  const destaque = pedeDecisao && corte.cenas_validadas !== 1;
  const icone = ICONE[tom];
  const tocar = () => {
    playerRef.current?.seekTo(data.trecho_seg);
    playerRef.current?.play();
  };
  return (
    <Linha destaque={destaque}>
      <div className={`flex min-w-0 items-center gap-3 ${destaque ? 'flex-1 basis-64' : ''}`}>
        <Icon name={icone.nome} className={`flex-none ${icone.cor}`} />
        <p role="status" className="m-0 min-w-0">{texto}</p>
      </div>
      {destaque ? null : (
        <LinkDeAcao
          className="text-pequeno"
          aria-expanded={aberto}
          aria-controls={acoesId}
          onClick={() => setAberto(!aberto)}
        >
          {aberto ? 'Fechar' : 'Conferir a sincronia'}
        </LinkDeAcao>
      )}
      <div id={acoesId} hidden={!destaque && !aberto} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 [&[hidden]]:hidden">
        <AcoesDaSincronia
          projetoId={projetoId}
          corteId={corte.id}
          trechoNaLiveSeg={data.trecho_na_live_seg}
          onTocar={tocar}
          curtoParaMedir={data.curto_para_medir}
          onConferirLayout={conferirLayout ? abrirAbaDeLayout : undefined}
          onRegerar={regerar ? onRegerarBruto : undefined}
          medir={data.pode_medir ? (data.medicao ? 'Medir de novo' : 'Medir este bruto') : undefined}
        />
      </div>
    </Linha>
  );
}

function Linha({ destaque = false, children }: { destaque?: boolean; children: React.ReactNode }) {
  const moldura = destaque ? 'rounded-campo border border-fio bg-vidro px-3 py-2 text-fg-2' : 'px-0.5 text-fg-3';
  return (
    <div
      data-parte="parecer-da-sincronia"
      className={`mb-2 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-pequeno ${moldura}`}
    >
      {children}
    </div>
  );
}
