import { useQueries } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Icon } from '@/components/ui/icon';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { sincroniaPorParteApi } from '@/features/editor/api/sincroniaPorParte';
import { dizerAtrasoDaWebcam, webcamSemResposta } from '@/features/editor/fase1/regrasDaParte';
import { estaRiscado } from '@/features/editor/riscarCorte';
import { segParaHms } from '@/features/editor/timeUtils';
import type { Corte } from '@/types/models';

/**
 * RN-56 e RN-69: no vídeo montado, as passagens de uma live em que a webcam atrasou do começo
 * ao fim. A emenda não corrige isso; o ajuste é no corte, e respondido lá o aviso some daqui.
 */
export function AvisoDaWebcamNoVideo({ cortes }: { cortes: Corte[] }) {
  const vivos = cortes.filter((c) => !estaRiscado(c));
  const medidas = useQueries({
    queries: vivos.map((c) => ({
      queryKey: ['sincronia-por-parte', c.id, c.inicio_seg, c.fim_seg] as const,
      queryFn: () => sincroniaPorParteApi.obter(c.id),
    })),
  });
  const pendentes = vivos
    .map((corte, i) => ({
      corte,
      atrasadas: webcamSemResposta(medidas[i].data, corte.sincronia_por_parte ?? [], corte.audio_offset_ms ?? 0),
    }))
    .filter((p) => p.atrasadas.length > 0);
  if (!pendentes.length) return null;
  return (
    <div
      role="note"
      data-parte="aviso-da-webcam-no-video"
      className="flex flex-col gap-2 rounded-cartao border border-fio bg-vidro px-4 py-3 text-corpo text-fg-2 shadow-topo"
    >
      {pendentes.map(({ corte, atrasadas }) => (
        <div key={corte.id} className="flex flex-wrap items-start gap-x-3 gap-y-2">
          <Icon name="triangle-alert" className="mt-0.5 flex-none text-aviso" />
          <p className="min-w-0 flex-1 basis-64">
            A webcam parece fora da voz e saiu sem correção:{' '}
            {atrasadas
              .map((a) => `${segParaHms(a.inicio_seg)} → ${segParaHms(a.fim_seg)}, ${dizerAtrasoDaWebcam(a.atraso_ms)}`)
              .join('; ')}
            .
          </p>
          <LinkDeAcao asChild>
            <Link to={`/projetos/${corte.projeto_id}/cortes/${corte.id}`}>Ajustar no corte {corte.numero}</Link>
          </LinkDeAcao>
        </div>
      ))}
    </div>
  );
}
