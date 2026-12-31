import type { RefObject } from 'react';
import { Button } from '@/components/ui/button';
import { NotaDoBruto } from '@/features/editor/avaliacao/NotaDoBruto';
import type { PlayerHandle } from '@/features/editor/fase1/PlayerPanel';
import type { Corte, StatusExportCorte } from '@/types/models';
import { Icon } from '@/upgrade/Icon';
import { montarTira } from '@/upgrade/tiraDoCorte';
import { TiraDoCorteAp } from '@/upgrade/TiraDoCorteAp';
import { ParecerDaSincronia } from './ParecerDaSincronia';

interface Props {
  projetoId: string;
  corte: Corte;
  status?: StatusExportCorte;
  brutoPronto: boolean;
  statusDoBruto?: string;
  playerRef: RefObject<PlayerHandle | null>;
  onAbrirMetadados: () => void;
  onRegerarBruto?: () => void;
}

/** O que a Pós diz do corte acima do player: a tira, a nota e o parecer da sincronia (RN-56). */
export function TopoDaPos({ projetoId, corte, status, brutoPronto, statusDoBruto, playerRef, onAbrirMetadados, onRegerarBruto }: Props) {
  return (
    <>
      {status ? (
        // D-746: a mesma tira da lista de Cortes — o operador não precisa
        // voltar à lista para saber se o corte tem capa e metadados. O
        // painel de fases do render continua: ele diz o que ESTA execução
        // roda; a tira diz o estado do corte.
        <div className="flex flex-wrap items-center gap-2.5 px-0.5 pb-2">
          <TiraDoCorteAp tira={montarTira(status, corte.status)} />
          <span className="flex-1" />
          <NotaDoBruto projetoId={projetoId} corteId={corte.id} inicioSeg={corte.inicio_seg} brutoPronto={brutoPronto} />
          <Button
            type="button"
            variant="secundario"
            size="pq"
            onClick={onAbrirMetadados}
            title="Metadados do corte — abre aqui, sem sair da Pós"
          >
            <Icon name="tags" />
            Metadados
          </Button>
        </div>
      ) : null}
      <ParecerDaSincronia
        key={corte.id}
        projetoId={projetoId}
        corte={corte}
        statusDoBruto={statusDoBruto}
        playerRef={playerRef}
        onRegerarBruto={onRegerarBruto}
      />
    </>
  );
}
