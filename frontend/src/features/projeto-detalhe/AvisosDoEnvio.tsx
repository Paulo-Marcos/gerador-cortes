import { Icon } from '@/components/ui/icon';
import { cn } from '@/lib/utils';
import type { StatusExportCorte } from '@/types/models';
import { AvisoDoFinalAntigo } from './AvisoDoFinalAntigo';

/**
 * O que conferir antes de publicar no YouTube: o vídeo de um bruto anterior (RN-76) e os
 * capítulos que o YouTube ignoraria (RN-74). Só avisa.
 */
export function AvisosDoEnvio({ cortes, className }: { cortes: StatusExportCorte[]; className?: string }) {
  const comAviso = cortes.filter((corte) => corte.avisos_do_envio?.length);
  return (
    <>
      <AvisoDoFinalAntigo cortes={cortes} className={className} />
      {comAviso.length > 0 && (
        // Um lote grande com o mesmo aviso não pode empurrar o botão para fora da tela.
        <ul aria-label="Avisos do envio" className={cn('mt-3 max-h-24 space-y-1 overflow-y-auto text-pequeno text-aviso', className)}>
          {comAviso.map((corte) => (
            <li key={corte.corte_id} className="flex items-start gap-1.5">
              <Icon name="triangle-alert" className="mt-0.5 shrink-0" />
              <span>
                Corte #{corte.numero}, {corte.avisos_do_envio?.join('; ')}.
              </span>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
