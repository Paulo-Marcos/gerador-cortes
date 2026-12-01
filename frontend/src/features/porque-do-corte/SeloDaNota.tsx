import { Anel } from '@/components/ui/anel';
import { cn } from '@/lib/utils';
import type { TomDoSelo } from '@/upgrade/SeloDeEstado';
import { COR_DO_ANEL_DA_NOTA, dicaDaNota, lerNotaDoCorte, NOTA_MAXIMA } from './notaDoCorte';

// A faixa da nota também no número: com 30 px o arco é fino, e o número é o que se lê.
const TINTA_DA_NOTA: Partial<Record<TomDoSelo, string>> = { ok: 'text-ok', info: 'text-info', aviso: 'text-aviso' };

/**
 * D-886: a nota que a IA deu ao corte, na barra de ações das três telas de um corte.
 * D-1158 (DIRECAO §7.3): o selo "IA 22/30" virou o anel da nota e o "Por quê", num botão só
 * que abre o porquê (o mesmo que a tecla W). O nome do botão vem do conteúdo: o leitor de
 * tela ouve "Nota da IA 22 de 30" (o `aria-label` do anel) e "Por quê", o que está escrito.
 * Corte sem nota não desenha nada: um anel vazio pareceria "nota zero".
 */
export function SeloDaNota({
  score,
  onAbrir,
}: {
  score: Record<string, number> | undefined;
  onAbrir: () => void;
}) {
  const nota = lerNotaDoCorte(score);
  if (!nota) return null;
  return (
    <button
      type="button"
      title={dicaDaNota(nota)}
      onClick={onAbrir}
      className="inline-flex flex-none cursor-pointer items-center gap-2 rounded-pilula border-0 bg-transparent py-0 pl-0 pr-1 text-pequeno text-fg-2 hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco"
    >
      <Anel
        valor={(nota.total / NOTA_MAXIMA) * 100}
        rotulo={`Nota da IA ${nota.total} de ${NOTA_MAXIMA}`}
        cor={COR_DO_ANEL_DA_NOTA[nota.tom] ?? 'iris'}
        tamanho={30}
        espessura={3}
      >
        <span className={cn('num text-micro', TINTA_DA_NOTA[nota.tom])}>{nota.total}</span>
      </Anel>
      <span>Por quê</span>
    </button>
  );
}
