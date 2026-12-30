import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { useEscrevendoPost } from './FaltaOTexto';
import { usePostDoShort } from './useShortsDoCorte';

interface Props {
  /** Liga a explicação ao botão desligado (`aria-describedby`). */
  id?: string;
  shortId: string;
  /** Vem do servidor; vazio = a capa pode ser gerada, e aqui não aparece nada. */
  impedimento: string;
  onEscreverTitulo?: () => void;
  className?: string;
}

/** RN-91: por que a capa com texto não pode ser gerada agora, e a saída ao lado. */
export function CapaSemTitulo({ id, shortId, impedimento, onEscreverTitulo, className }: Props) {
  const escrevendo = useEscrevendoPost(shortId, usePostDoShort(shortId).data);
  if (!impedimento) return null;
  return (
    <div className={cn('grid justify-items-start gap-1.5', className)}>
      <p id={id} className="text-micro leading-snug text-fg-2">
        {escrevendo ? 'A IA está escrevendo o título. A capa libera assim que ele chegar.' : impedimento}
      </p>
      {!escrevendo && onEscreverTitulo && (
        <Button
          type="button"
          size="pq"
          variant="fantasma"
          onClick={(e) => {
            e.stopPropagation();
            onEscreverTitulo();
          }}
        >
          Escrever título
        </Button>
      )}
    </div>
  );
}
