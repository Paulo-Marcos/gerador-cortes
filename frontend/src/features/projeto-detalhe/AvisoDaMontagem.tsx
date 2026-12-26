import { semCreditoNosCortes, useMetadadosDosCortes } from '@/features/metadata/useMetadadosDosCortes';
import { AvisoDoVideoMontado } from '@/features/projetos/AvisoDoVideoMontado';
import type { Projeto } from '@/types/models';

const SEM_VIDEO = new Set<Projeto['status']>(['pendente', 'baixando', 'transcrevendo', 'erro']);

/** RN-71: em Cortes da live, o crédito de todos os cortes que vão ao ar; antes do vídeo, nada. */
export function AvisoDaMontagem({ projeto, cortes }: { projeto: Projeto | undefined; cortes: { corte_id: string }[] }) {
  const montado = projeto?.video_montado;
  const doVideo = montado ? cortes.map((c) => ({ id: c.corte_id })) : [];
  const metadados = useMetadadosDosCortes(doVideo);
  if (!montado || SEM_VIDEO.has(projeto.status)) return null;
  const faltam = doVideo.length > 0 ? semCreditoNosCortes(doVideo.map((c) => metadados[c.id])) : null;
  return <AvisoDoVideoMontado montado={montado} conferirAWebcam semCredito={faltam} />;
}
