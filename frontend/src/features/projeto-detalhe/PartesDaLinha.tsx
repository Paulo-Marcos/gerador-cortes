import { useState } from 'react';
import { Anel, type CorDoAnel } from '@/components/ui/anel';
import { Icon } from '@/components/ui/icon';
import { IconButton } from '@/components/ui/icon-button';
import { Miniatura } from '@/components/ui/miniatura';
import { Selo } from '@/components/ui/selo';
import { lerNotaDoCorte, NOTA_MAXIMA } from '@/features/porque-do-corte/notaDoCorte';
import { cn } from '@/lib/utils';
import type { TomDoSelo } from '@/upgrade/SeloDeEstado';
import type { SELO_DO_CORTE } from './leituraDoMapa';

// D-1149 (E-069 H-16) · As células da linha do corte que não decidem nada: o número com a
// ordem, a capa, a nota e o selo. A linha (`CorteLinhaAp`) junta e liga.

/**
 * D-1232 (DIRECAO §8.1): a lista fica sobre a aurora da capa, em `bg-painel`. Ali o texto
 * miúdo vai em `fg-2` e o de ação em `iris-2` (`iris` não passa). A linha realçada (aberta
 * ou marcada pela caixinha) soma `vidro-2` ou `iris-suave` ao painel, e só `fg` passa.
 */
export const miudoDaLinha = (realcada: boolean) => (realcada ? 'text-fg' : 'text-fg-2');
export const acentoDaLinha = (realcada: boolean) => (realcada ? 'text-fg' : 'text-iris-2');

/** A ação da linha. Realçada, ela é `fg` como o resto, e o sublinhado diz que é ação. */
export const classeDaAcao = (realcada: boolean) =>
  cn(acentoDaLinha(realcada), realcada && 'underline underline-offset-[3px] hover:text-fg');

/** O título soma o risco do rejeitado. Na linha realçada ele não pode ficar roxo ao pairar. */
export function tintaDoTitulo(realcada: boolean, riscado: boolean) {
  if (riscado) return cn(miudoDaLinha(realcada), 'line-through', realcada && 'hover:text-fg');
  return realcada ? 'hover:text-fg hover:underline hover:underline-offset-[3px]' : undefined;
}

/**
 * De quem é a vez. O selo tingido vai sobre painel sólido: na linha marcada, sobre `painel`,
 * o verde dá 4,4. O tom inerte (`fg-3`) não passa nem assim.
 */
export function SeloDaLinha({ selo }: { selo: (typeof SELO_DO_CORTE)[keyof typeof SELO_DO_CORTE] }) {
  return (
    <span>
      <span className="inline-flex rounded-pilula bg-painel-solido">
        <Selo tom={selo.tom} className={selo.tom === 'inerte' ? '[--c:var(--cc-fg-2)]' : undefined}>
          {selo.texto}
        </Selo>
      </span>
    </span>
  );
}

/**
 * O número e a ordem. Reordenar fica antes da capa: é a única ação que muda a LISTA e não o
 * corte, e misturá-la com as outras à direita confundia os dois gestos (D-599).
 */
export function OrdemDaLinha({
  numero,
  podeSubir,
  podeDescer,
  reordenando,
  onMover,
}: {
  numero: number;
  podeSubir: boolean;
  podeDescer: boolean;
  reordenando: boolean;
  onMover: (delta: -1 | 1) => void;
}) {
  return (
    <span className="flex items-center gap-1">
      <span className="num w-6 text-right text-pequeno">{numero}</span>
      <span className="flex flex-col">
        <IconButton
          variant="fantasma"
          size="pq"
          onClick={() => onMover(-1)}
          disabled={!podeSubir || reordenando}
          aria-label={`Mover corte ${numero} para cima`}
          className="h-6"
        >
          <Icon name="chevron-up" />
        </IconButton>
        <IconButton
          variant="fantasma"
          size="pq"
          onClick={() => onMover(1)}
          disabled={!podeDescer || reordenando}
          aria-label={`Mover corte ${numero} para baixo`}
          className="h-6"
        >
          <Icon name="chevron-down" />
        </IconButton>
      </span>
    </span>
  );
}

/**
 * A capa abre o corte no editor. Sem capa, o desenho vazio da `Miniatura`. A limpeza de mídia
 * apaga a capa do disco: a imagem que não carrega também cai no desenho vazio, em vez do
 * ícone de imagem quebrada (D-878). O `error` da `<img>` chega ao invólucro pelo React.
 */
export function CapaDaLinha({
  numero,
  src,
  riscada,
  onAbrir,
}: {
  numero: number;
  src: string | undefined;
  riscada: boolean;
  onAbrir: () => void;
}) {
  const visivel = useCapaQueCarrega(src);
  return (
    <button
      type="button"
      onClick={onAbrir}
      aria-label={`Abrir o corte ${numero} no editor`}
      className="block w-full rounded-ladrilho p-0 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco"
    >
      <Miniatura src={visivel.src} onError={visivel.aoFalhar} riscada={riscada} />
    </button>
  );
}

/** A capa que não carregou some (fica o desenho vazio); trocar de capa (`?v=` novo) tenta de novo. */
export function useCapaQueCarrega(src: string | undefined) {
  const [quebrada, setQuebrada] = useState<string>();
  return { src: src && src !== quebrada ? src : undefined, aoFalhar: () => setQuebrada(src) };
}

const COR_DA_NOTA: Partial<Record<TomDoSelo, CorDoAnel>> = { ok: 'ok', info: 'info', aviso: 'aviso' };

/**
 * D-886: a nota que a IA deu ao corte, agora num anel (DIRECAO §7.2: "Nota em anel"). É
 * botão: abre o porquê, como a tecla W. Sem nota, nada — um anel vazio pareceria nota zero.
 */
export function NotaDaLinha({ score, onAbrir }: { score: Record<string, number> | undefined; onAbrir: () => void }) {
  const nota = lerNotaDoCorte(score);
  if (!nota) return null;
  const rotulo = `Nota da IA ${nota.texto}. Ver por que a IA escolheu este corte`;
  return (
    <button
      type="button"
      onClick={onAbrir}
      title={rotulo}
      aria-label={rotulo}
      className="inline-flex rounded-pilula p-0 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco"
    >
      <Anel
        valor={(nota.total / NOTA_MAXIMA) * 100}
        rotulo={`Nota da IA: ${nota.total} de ${NOTA_MAXIMA}`}
        cor={COR_DA_NOTA[nota.tom] ?? 'iris'}
        tamanho={34}
        espessura={3}
      >
        <span className="num text-micro">{nota.total}</span>
      </Anel>
    </button>
  );
}
