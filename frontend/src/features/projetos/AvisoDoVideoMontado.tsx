import { Link } from 'react-router-dom';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { Icon } from '@/components/ui/icon';
import type { Projeto } from '@/types/models';

/**
 * RN-69: o que o vídeo montado pede de você e o app não faz sozinho. `conferirAWebcam` só
 * onde se vê o vídeo: em Metadados, o assunto é a descrição.
 */
export function AvisoDoVideoMontado({
  montado,
  conferirAWebcam = false,
}: {
  montado: Projeto['video_montado'] | undefined;
  conferirAWebcam?: boolean;
}) {
  if (!montado) return null;
  const semCorrecao = conferirAWebcam ? montado.sem_correcao.length : 0;
  return (
    <div
      role="note"
      data-parte="aviso-do-video-montado"
      className="flex flex-wrap items-start gap-x-3 gap-y-2 rounded-cartao border border-fio bg-vidro px-4 py-3 text-corpo text-fg-2 shadow-topo"
    >
      <Icon name="triangle-alert" className="mt-0.5 flex-none text-aviso" />
      <div className="flex min-w-0 flex-1 basis-64 flex-col gap-1">
        <p>
          Vídeo montado com passagens de lives. A descrição sai sem o crédito delas: acrescente à mão antes de publicar.
        </p>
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
