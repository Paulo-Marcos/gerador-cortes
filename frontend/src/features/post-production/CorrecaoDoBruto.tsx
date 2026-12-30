import { useState, type RefObject } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { sincroniaPorParteApi } from '@/features/editor/api/sincroniaPorParte';
import type { PlayerHandle } from '@/features/editor/fase1/PlayerPanel';
import { Icon } from '@/upgrade/Icon';
import type { Corte } from '@/types/models';
import { dizerCorrecao, mostrarCorrecao } from './correcaoDoBruto';
import { somDoCortePath } from './postProductionNavigation';

/** De quanto em quanto se pergunta se a conferência acabou. */
const CONFERINDO_MS = 5_000;

const ICONE = {
  conferindo: { nome: 'loader', cor: 'text-fg-3 animate-spin motion-reduce:animate-none' },
  no_tempo: { nome: 'circle-check', cor: 'text-ok' },
  fora: { nome: 'triangle-alert', cor: 'text-aviso' },
  nao_deu: { nome: 'triangle-alert', cor: 'text-aviso' },
} as const;

interface Props {
  projetoId: string;
  corte: Pick<Corte, 'id' | 'cenas_validadas'>;
  /** O bruto pronto traz outra conferência. */
  statusDoBruto?: string;
  playerRef: RefObject<PlayerHandle | null>;
}

/** RN-56: a webcam que o app corrigiu sozinho, e se ficou no tempo. Não segura a etapa. */
export function CorrecaoDoBruto({ projetoId, corte, statusDoBruto, playerRef }: Props) {
  const { data } = useQuery({
    queryKey: ['correcao-do-bruto', corte.id, statusDoBruto] as const,
    queryFn: () => sincroniaPorParteApi.conferencia(corte.id),
    refetchInterval: (consulta) => (consulta.state.data?.situacao === 'conferindo' ? CONFERINDO_MS : false),
  });
  const marcar = useMutation({ mutationFn: () => sincroniaPorParteApi.marcarComoVista(corte.id) });
  // Tocado, o aviso só some na próxima vez que a Pós abrir: é ouvindo que ele decide acertar.
  const [tocadoAgora, setTocadoAgora] = useState(false);
  if (!data || !(tocadoAgora || mostrarCorrecao(data, corte.cenas_validadas === 1))) return null;

  function tocar(seg: number, conferido: boolean) {
    playerRef.current?.seekTo(seg);
    playerRef.current?.play();
    if (!conferido) return;
    setTocadoAgora(true);
    marcar.mutate();
  }
  const icone = ICONE[data.situacao];
  return (
    <div
      data-parte="correcao-do-bruto"
      className="mb-2 flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-campo border border-fio bg-vidro px-3 py-2 text-pequeno text-fg-2"
    >
      <Icon name={icone.nome} className={`flex-none ${icone.cor}`} />
      <p role="status" className="m-0 min-w-0 flex-1 basis-64">
        {dizerCorrecao(data)}
      </p>
      <Button
        type="button"
        variant="secundario"
        size="pq"
        // Antes do resultado, tocar não é resposta: ele ainda vai chegar.
        onClick={() => tocar(data.trecho_seg, data.situacao !== 'conferindo')}
      >
        <Icon name="play" />
        Tocar um trecho com fala
      </Button>
      <LinkDeAcao asChild className="text-pequeno">
        <Link to={somDoCortePath(projetoId, corte.id, data.trecho_na_live_seg ?? undefined)}>Acertar à mão</Link>
      </LinkDeAcao>
    </div>
  );
}
