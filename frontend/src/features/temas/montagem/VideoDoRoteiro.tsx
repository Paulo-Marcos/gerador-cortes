import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { cn } from '@/lib/utils';
import { Icon } from '@/upgrade/Icon';
import type { VideoDoTema } from './montagensApi';

interface VideoDoRoteiroProps {
  /** O vídeo que o tema já gerou, se algum. */
  video: VideoDoTema | null | undefined;
  /** Quantas passagens do roteiro não têm vídeo no disco. */
  semVideo: number;
  gerando: boolean;
  onGerar: () => void;
}

/**
 * RN-69: gerar o vídeo do roteiro, ou abrir o que já existe. A única primária da tela. Uma linha
 * só, com uma mensagem por vez: mais alta que isso, empurra para fora da janela de notebook a
 * passagem para onde se arrasta.
 */
export function VideoDoRoteiro({ video, semVideo, gerando, onGerar }: VideoDoRoteiroProps) {
  const atual = video?.do_roteiro_atual ? video : null;
  const anterior = video && !atual ? video : null;
  const seGera = atual?.situacao !== 'montando' && atual?.situacao !== 'pronto';
  const bloqueado = seGera && semVideo > 0;

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <p
        role={atual?.situacao === 'falhou' ? 'alert' : 'status'}
        className={cn(
          'min-w-0 flex-1 basis-64 text-pequeno [overflow-wrap:anywhere]',
          bloqueado || atual?.situacao === 'falhou' ? 'text-aviso' : 'text-fg-2',
        )}
      >
        {bloqueado ? faltaOVideo(semVideo) : mensagem(atual, anterior)}
      </p>
      {anterior ? (
        <LinkDeAcao asChild>
          <Link to={`/projetos/${anterior.projeto_id}`}>Abrir o anterior</Link>
        </LinkDeAcao>
      ) : null}
      {atual?.situacao === 'montando' ? (
        <LinkDeAcao asChild>
          <Link to={`/projetos/${atual.projeto_id}`}>Acompanhar</Link>
        </LinkDeAcao>
      ) : null}
      {atual?.situacao === 'pronto' ? (
        <Button asChild variant="primario">
          <Link to={`/projetos/${atual.projeto_id}`}>
            <Icon name="film" size={16} />
            Abrir o vídeo
          </Link>
        </Button>
      ) : null}
      {seGera ? (
        <Button variant="primario" carregando={gerando} disabled={bloqueado} onClick={onGerar}>
          <Icon name="film" size={16} />
          {gerando ? 'Começando…' : verbo(atual, anterior)}
        </Button>
      ) : null}
    </div>
  );
}

function verbo(atual: VideoDoTema | null, anterior: VideoDoTema | null) {
  if (atual) return 'Gerar de novo';
  return anterior ? 'Gerar outro vídeo' : 'Gerar vídeo';
}

const faltaOVideo = (quantas: number) =>
  quantas === 1
    ? 'Falta o vídeo de uma passagem, marcada abaixo. Baixe a live de novo ou tire a passagem.'
    : `Falta o vídeo de ${quantas} passagens, marcadas abaixo. Baixe as lives de novo ou tire as passagens.`;

function mensagem(atual: VideoDoTema | null, anterior: VideoDoTema | null) {
  switch (atual?.situacao) {
    case 'montando':
      return 'Montando o vídeo… Pode seguir usando o app.';
    case 'pronto':
      return 'O vídeo deste roteiro está pronto.';
    case 'falhou':
      return `A montagem falhou: ${atual.motivo || 'o app não guardou o motivo.'}`;
    case 'sem_arquivo':
      return 'O vídeo deste roteiro já saiu do disco. Os cortes e os textos dele continuam.';
  }
  if (anterior) return 'O roteiro mudou desde o último vídeo. Gerar cria outro, e o anterior fica.';
  return 'Junta as passagens num vídeo novo, com um corte pronto para editar. As lives não mudam.';
}
