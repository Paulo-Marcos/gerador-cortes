import { useLivesSemCredito } from '@/features/metadata/useMetadadosDosCortes';
import { AvisoDoVideoMontado } from '@/features/projetos/AvisoDoVideoMontado';
import type { Corte, Projeto } from '@/types/models';

const SEM_VIDEO = new Set<Projeto['status']>(['pendente', 'baixando', 'transcrevendo', 'erro']);
type CorteDoVideo = Pick<Corte, 'id' | 'status'>;

/** Os que Metadados mostra: o proposto ainda não foi aceito, e o riscado não sai. */
const vaiAoAr = ({ status }: CorteDoVideo) => status === 'aprovado' || status === 'processado';

/** RN-71: em Cortes da live, o crédito de todos os cortes que vão ao ar; antes do vídeo, nada. */
export function AvisoDaMontagem({ projeto, cortes }: { projeto: Projeto | undefined; cortes: CorteDoVideo[] }) {
  const montado = projeto?.video_montado;
  const faltam = useLivesSemCredito(montado ? cortes.filter(vaiAoAr) : []);
  if (!montado || SEM_VIDEO.has(projeto.status)) return null;
  return <AvisoDoVideoMontado montado={montado} conferirAWebcam semCredito={cortes.length > 0 ? faltam : null} />;
}
