import { AvisoDoVideoMontado } from '@/features/projetos/AvisoDoVideoMontado';
import type { Corte, Projeto } from '@/types/models';
import { useLivesSemCredito } from './useMetadadosDosCortes';

interface Props {
  montado: Projeto['video_montado'] | undefined;
  /** O corte aberto em Metadados: o aviso é sobre a descrição dele. */
  corte: Pick<Corte, 'id'> | undefined;
}

/** RN-71: as lives que a descrição do corte aberto ainda não credita. */
export function AvisoDoCreditoNoCorte({ montado, corte }: Props) {
  const semCredito = useLivesSemCredito(montado && corte ? [corte] : []);
  return <AvisoDoVideoMontado montado={montado} semCredito={semCredito} />;
}
