import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { Icon } from '@/upgrade/Icon';
import { somDoCortePath } from './postProductionNavigation';
import { useMedirBruto } from './useMedirBruto';

interface Props {
  projetoId: string;
  corteId: string;
  trechoNaLiveSeg: number | null;
  onTocar: () => void;
  /** O texto do botão de medir. Sem ele, medir não acrescentaria nada. */
  medir?: string;
  onRegerar?: () => void;
  onConferirLayout?: () => void;
  curtoParaMedir?: boolean;
}

/** RN-56: o que o operador pode fazer com a sincronia deste bruto. */
export function AcoesDaSincronia({ projetoId, corteId, trechoNaLiveSeg, onTocar, medir, onRegerar, onConferirLayout, curtoParaMedir }: Props) {
  return (
    <>
      {onRegerar ? (
        <Button type="button" variant="secundario" size="pq" onClick={onRegerar}>
          <Icon name="scissors" />
          Regerar bruto
        </Button>
      ) : null}
      {onConferirLayout ? (
        <Button type="button" variant="secundario" size="pq" onClick={onConferirLayout}>
          <Icon name="monitor" />
          Conferir o layout
        </Button>
      ) : null}
      <Button type="button" variant="secundario" size="pq" onClick={onTocar}>
        <Icon name="play" />
        Tocar um trecho com fala
      </Button>
      {medir ? <BotaoDeMedir corteId={corteId}>{medir}</BotaoDeMedir> : null}
      <LinkDeAcao asChild className="text-pequeno">
        <Link to={somDoCortePath(projetoId, corteId, trechoNaLiveSeg ?? undefined)}>Acertar à mão</Link>
      </LinkDeAcao>
      {curtoParaMedir ? <span className="text-fg-3">Com menos de 3 minutos, não dá para medir este bruto.</span> : null}
    </>
  );
}

function BotaoDeMedir({ corteId, children }: { corteId: string; children: string }) {
  const medir = useMedirBruto(corteId);
  return (
    <Button type="button" variant="secundario" size="pq" disabled={medir.isPending} onClick={() => medir.mutate()}>
      <Icon name="gauge" />
      {children}
    </Button>
  );
}
