import { useState } from 'react';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { cn } from '@/lib/utils';

/** Acima disto a fala passa das três linhas à vista, e o cartão oferece o resto. */
const FALA_LONGA = 280;

export function Fala({ texto }: { texto: string }) {
  const [inteira, setInteira] = useState(false);
  if (!texto) return <p className="text-corpo text-fg-3">Sem fala transcrita neste intervalo.</p>;
  const longa = texto.length > FALA_LONGA;
  return (
    <div>
      <p className={cn('max-w-[90ch] break-words text-corpo text-fg-2', longa && !inteira && 'line-clamp-3')}>“{texto}”</p>
      {longa ? (
        <LinkDeAcao aria-expanded={inteira} onClick={() => setInteira(!inteira)}>
          {inteira ? 'Mostrar menos' : 'Ver a fala inteira'}
        </LinkDeAcao>
      ) : null}
    </div>
  );
}
