import type { CSSProperties, ReactNode } from 'react';
import { cn } from '@/lib/utils';

// ─────────────────────────────────────────────────────────────────
// D-746 · a moldura da arte: o PASSE-PARTOUT (`bg-poco`), a superfície atrás dela que
// separa "a live" do cartão que fala dela, e o FIO (`fio-2`) em volta. D-1289: o bisel e a
// vinheta saíram: a capa aparece como é, e o selo sobreposto traz o próprio fundo.
//
// D-1144 (E-069 H-14): o passe-partout (`--respiro`) é a única geometria de execução, e
// vai em variável CSS.
// ─────────────────────────────────────────────────────────────────

export function MolduraDeVideo({
  proporcao = '16/9',
  children,
  onClick,
  rotulo,
  mat = 8,
}: {
  proporcao?: string;
  children?: ReactNode;
  onClick?: () => void;
  /** aria-label — obrigatório quando a moldura é clicável. */
  rotulo?: string;
  /** Largura do passe-partout. 8px no card, 4px na linha de corte. */
  mat?: number;
}) {
  const Quadro = onClick ? 'button' : 'span';
  const geometria = { '--respiro': `${mat}px`, '--proporcao': proporcao.replace('/', ' / ') } as CSSProperties;
  return (
    <span style={geometria} className="block rounded-cartao bg-poco p-[var(--respiro)]">
      <Quadro
        {...(onClick
          ? { type: 'button' as const, onClick, 'aria-label': rotulo }
          : { 'aria-hidden': true })}
        className={cn(
          'relative block aspect-[var(--proporcao)] w-full overflow-hidden rounded-capa border-0 bg-poco p-0 shadow-[0_0_0_1px_var(--cc-fio-2)]',
          onClick &&
            'cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco',
        )}
      >
        {children}
      </Quadro>
    </span>
  );
}
