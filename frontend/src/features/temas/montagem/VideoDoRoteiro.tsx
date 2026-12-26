import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { cn } from '@/lib/utils';
import { Icon } from '@/upgrade/Icon';
import type { Montagem, VideoDoTema } from './montagensApi';
import { emGb, faltaParaGerar, passagensComOutroLayout } from './regrasDoVideo';

interface VideoDoRoteiroProps {
  montagem: Montagem;
  /** As passagens na ordem da tela. */
  ids: string[];
  gerando: boolean;
  onGerar: () => void;
}

/**
 * RN-69: gerar o vídeo do roteiro, ou abrir o que já existe. A única primária da tela. Uma
 * mensagem por vez, sem moldura: mais alta que isso, empurra para fora da janela de notebook a
 * passagem para onde se arrasta. A segunda linha só existe se houver passagem de outro layout.
 */
export function VideoDoRoteiro({ montagem, ids, gerando, onGerar }: VideoDoRoteiroProps) {
  const { video } = montagem;
  const atual = video?.do_roteiro_atual ? video : null;
  const anterior = video && !atual ? video : null;
  const seGera = atual?.situacao !== 'montando' && atual?.situacao !== 'pronto';
  const falta = seGera ? faltaParaGerar(montagem, ids) : null;
  const outroLayout = passagensComOutroLayout(montagem.outro_layout, ids);

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <p
        role={atual?.situacao === 'falhou' ? 'alert' : 'status'}
        className={cn(
          'min-w-0 flex-1 basis-64 text-pequeno [overflow-wrap:anywhere]',
          falta || atual?.situacao === 'falhou' ? 'text-aviso' : 'text-fg-2',
        )}
      >
        {falta ?? mensagem(montagem, atual, anterior)}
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
        <Button variant="primario" carregando={gerando} disabled={falta !== null} onClick={onGerar}>
          <Icon name="film" size={16} />
          {gerando ? 'Começando…' : verbo(atual, anterior)}
        </Button>
      ) : null}
      {outroLayout ? <p className="basis-full text-pequeno text-aviso">{outroLayout}</p> : null}
    </div>
  );
}

function verbo(atual: VideoDoTema | null, anterior: VideoDoTema | null) {
  if (atual) return 'Gerar de novo';
  return anterior ? 'Gerar outro vídeo' : 'Gerar vídeo';
}

/** "Montando o vídeo" já abre a frase; só o que foge dele, como a fila, se acrescenta. */
const passo = (video: VideoDoTema) =>
  video.passo && video.passo !== 'Montando o vídeo' ? ` · ${video.passo}` : '';

function mensagem(montagem: Montagem, atual: VideoDoTema | null, anterior: VideoDoTema | null) {
  switch (atual?.situacao) {
    case 'montando':
      return `Montando o vídeo… ${Math.round(atual.progresso)}%${passo(atual)}. Pode seguir usando o app.`;
    case 'pronto':
      return 'O vídeo deste roteiro está pronto.';
    case 'falhou':
      return `A montagem falhou: ${atual.motivo || 'o app não guardou o motivo.'}`;
    case 'sem_arquivo':
      return 'O vídeo deste roteiro já saiu do disco. Os cortes e os textos dele continuam.';
  }
  const espaco = montagem.espaco_preciso ? ` Pede ${emGb(montagem.espaco_preciso)} livres no disco enquanto monta.` : '';
  if (anterior) return `O roteiro mudou desde o último vídeo. Gerar cria outro, e o anterior fica.${espaco}`;
  return `Junta as passagens num vídeo novo, com um corte pronto para editar.${espaco}`;
}
