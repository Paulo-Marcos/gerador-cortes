import { cn } from '@/lib/utils';
import { Icon } from '@/upgrade/Icon';

/** A nota de 1 a 5 do bruto, na aba Avaliação, na faixa do Bruto e na Pós. */
export function NotaEmEstrelas({ nota }: { nota: number }) {
  return (
    <span role="img" className="flex items-center gap-0.5" aria-label={`Nota ${nota} de 5`}>
      {[1, 2, 3, 4, 5].map((n) => (
        <Icon
          key={n}
          name="star"
          className={cn('text-fg-2', n <= nota && 'fill-aviso text-aviso')}
        />
      ))}
    </span>
  );
}
