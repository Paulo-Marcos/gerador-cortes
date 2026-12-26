import { Icon } from '@/components/ui/icon';
import { cn } from '@/lib/utils';
import type { StatusExportCorte } from '@/types/models';

/**
 * RN-76: o bruto foi regerado depois do render, então o vídeo pronto leva os trechos de
 * antes. Aparece onde o vídeo sai para o público; só avisa, quem decide é o operador.
 */
export function AvisoDoFinalAntigo({
  cortes,
  className,
}: {
  cortes: Pick<StatusExportCorte, 'numero' | 'final_defasado'>[];
  className?: string;
}) {
  const antigos = cortes.filter((corte) => corte.final_defasado).map((corte) => `#${corte.numero}`);
  if (antigos.length === 0) return null;
  const um = antigos.length === 1;
  return (
    <p role="status" className={cn('mt-3 flex items-start gap-1.5 text-pequeno text-aviso', className)}>
      <Icon name="triangle-alert" className="mt-0.5 shrink-0" />
      <span>
        {um ? 'O vídeo pronto do corte' : 'Os vídeos prontos dos cortes'} {antigos.join(', ')}{' '}
        {um ? 'é' : 'são'} de antes do bruto atual e {um ? 'vai' : 'vão'} com os trechos antigos. Para levar os de
        agora, renderize de novo na Pós.
      </span>
    </p>
  );
}
