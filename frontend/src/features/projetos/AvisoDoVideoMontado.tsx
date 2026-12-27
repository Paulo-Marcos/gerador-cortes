import { Link } from 'react-router-dom';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { Icon } from '@/components/ui/icon';
import type { Projeto } from '@/types/models';

/**
 * RN-69 e RN-71: o que o vídeo montado pede de você e o app não fez sozinho; sem nada a pedir,
 * some. `conferirAWebcam` só onde se vê o vídeo: em Metadados, o assunto é a descrição.
 * `semCredito` são as lives que faltam nela; sem essa conta, o aviso vale para todas.
 */
export function AvisoDoVideoMontado({
  montado,
  conferirAWebcam = false,
  semCredito,
}: {
  montado: Projeto['video_montado'] | undefined;
  conferirAWebcam?: boolean;
  semCredito?: string[] | null;
}) {
  if (!montado) return null;
  const semCorrecao = conferirAWebcam ? montado.sem_correcao.length : 0;
  const creditado = semCredito?.length === 0;
  if (creditado && semCorrecao === 0) return null;
  return (
    <div
      role="note"
      data-parte="aviso-do-video-montado"
      className="flex flex-wrap items-start gap-x-3 gap-y-2 rounded-cartao border border-fio bg-vidro px-4 py-3 text-corpo text-fg-2 shadow-topo"
    >
      <Icon name="triangle-alert" className="mt-0.5 flex-none text-aviso" />
      <div className="flex min-w-0 flex-1 basis-64 flex-col gap-1">
        {creditado ? null : (
          <p>
            {semCredito
              ? `Falta na descrição o link de: ${semCredito.join('; ')}. Acrescente à mão antes de publicar.`
              : 'Vídeo montado com passagens de lives. A descrição sai sem o crédito delas: acrescente à mão antes de publicar.'}
          </p>
        )}
        {semCorrecao > 0 ? (
          <p>
            {semCorrecao === 1
              ? 'Em uma passagem não deu para medir a webcam'
              : `Em ${semCorrecao} passagens não deu para medir a webcam`}
            : confira se a boca bate com a voz.
          </p>
        ) : null}
      </div>
      <LinkDeAcao asChild>
        <Link to={`/temas/${montado.tema_id}/montagem`}>Ver o roteiro</Link>
      </LinkDeAcao>
    </div>
  );
}
