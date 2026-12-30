// RN-91: o render escreve título e descrição sozinho. Isto conta em que pé está — e, quando
// a IA falha, que o vídeo saiu sem texto, com o botão de tentar de novo.
import { useIsMutating } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { mensagemErro } from '@/lib/mensagemErro';
import { cn } from '@/lib/utils';
import { Icon } from '@/upgrade/Icon';
import type { PostDoShortApi } from './shortsApi';
import { gerarPostKey, useGerarPost, usePostDoShort } from './useShortsDoCorte';

/** Alguém está escrevendo o post agora: o servidor (render) ou um botão desta tela. */
export function useEscrevendoPost(shortId: string, post: PostDoShortApi | undefined): boolean {
  const nestaTela = useIsMutating({ mutationKey: gerarPostKey(shortId) }) > 0;
  return nestaTela || Boolean(post?.escrevendo);
}

interface Props {
  shortId: string;
  /** Há MP4 final: daqui em diante, a falta do texto é pendência. */
  renderizado: boolean;
  className?: string;
}

export function FaltaOTexto({ shortId, renderizado, className }: Props) {
  const post = usePostDoShort(shortId).data;
  const gerar = useGerarPost(shortId);
  const escrevendo = useEscrevendoPost(shortId, post);

  if (escrevendo) {
    return (
      <p role="status" className={cn('flex items-center gap-1.5 text-micro text-fg-2', className)}>
        <Icon name="loader-2" className="flex-none animate-spin" />
        A IA está escrevendo título e descrição…
      </p>
    );
  }
  if (!post || post.gerado || !(renderizado || post.erro)) return null;

  const motivo = gerar.isError ? mensagemErro(gerar.error, 'a IA não respondeu') : post.erro;
  return (
    <div role="alert" className={cn('grid gap-1.5', className)}>
      <p className="flex items-start gap-1.5 text-micro leading-snug text-aviso">
        <Icon name="triangle-alert" className="mt-px flex-none" />
        <span className="min-w-0 break-words">
          Faltou o título e a descrição deste short{motivo ? `: ${motivo}` : '.'}
        </span>
      </p>
      {/* Sem dizer qual IA: vale o padrão da etapa. */}
      <Button
        type="button"
        size="pq"
        variant="secundario"
        className="justify-self-start"
        onClick={() => gerar.mutate(undefined)}
      >
        Tentar de novo
      </Button>
    </div>
  );
}
