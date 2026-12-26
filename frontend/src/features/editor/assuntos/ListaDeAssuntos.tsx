import { useState } from 'react';
import { IconButton } from '@/components/ui/icon-button';
import { Popover, PopoverContent, PopoverFechar, PopoverTrigger } from '@/components/ui/popover';
import { tempoDaLive } from '@/lib/posicaoNoMapa';
import { cn } from '@/lib/utils';
import { Icon } from '@/upgrade/Icon';
import type { AssuntoDaLive } from '../api/assuntos';
import { FERRAMENTA_TEXTO, FOCO } from '../salaDoEditor';
import { duracaoDoAssunto, quantosAssuntos } from './leituraDosAssuntos';

/** O painel para antes da barra de "Riscar" e "Aprovar", que flutua no pé da janela. */
const ACIMA_DA_BARRA_DE_ACAO = 80;

interface ListaDeAssuntosProps {
  assuntos: AssuntoDaLive[];
  atual: AssuntoDaLive | undefined;
  onIrPara: (seg: number) => void;
}

/** Fica aberta enquanto se usa o player: é assistindo que se confere a separação. */
export function ListaDeAssuntos({ assuntos, atual, onIrPara }: ListaDeAssuntosProps) {
  const [aberta, setAberta] = useState(false);
  return (
    <Popover open={aberta} onOpenChange={setAberta}>
      <PopoverTrigger className={cn(FERRAMENTA_TEXTO, 'ml-auto')}>
        <Icon name="list" />
        Assuntos · {quantosAssuntos(assuntos)}
      </PopoverTrigger>
      <PopoverContent
        align="end"
        collisionPadding={{ bottom: ACIMA_DA_BARRA_DE_ACAO }}
        aria-label="Assuntos da live"
        onInteractOutside={(e) => e.preventDefault()}
        className="flex max-h-[var(--radix-popover-content-available-height)] w-[360px] flex-col gap-2"
      >
        <div className="flex items-center justify-between">
          <h3 className="text-corpo font-semibold text-fg">Assuntos da live</h3>
          <PopoverFechar asChild>
            <IconButton variant="fantasma" size="pq" aria-label="Fechar" title="Fechar">
              <Icon name="x" />
            </IconButton>
          </PopoverFechar>
        </div>
        {/* Altura própria: o Radix só mede a dele depois de desenhar, e sem limite nesse
            instante não haveria o que rolar até o assunto do momento. */}
        <ol className="-mx-2 flex max-h-[calc(100vh-380px)] min-h-32 flex-col gap-0.5 overflow-y-auto">
          {assuntos.map((assunto) => (
            <ItemDoMapa key={assunto.id} assunto={assunto} atual={assunto === atual} onIrPara={onIrPara} />
          ))}
        </ol>
      </PopoverContent>
    </Popover>
  );
}

/** Abre a lista já no assunto do momento, que numa live longa ficaria fora da vista. */
const mostrarAoAbrir = (item: HTMLElement | null) => item?.scrollIntoView({ block: 'center' });

function ItemDoMapa({
  assunto,
  atual,
  onIrPara,
}: {
  assunto: AssuntoDaLive;
  atual: boolean;
  onIrPara: (seg: number) => void;
}) {
  const [eraOAtualAoAbrir] = useState(atual);
  return (
    <li ref={eraOAtualAoAbrir ? mostrarAoAbrir : undefined}>
      <button
        type="button"
        aria-current={atual || undefined}
        onClick={() => onIrPara(assunto.inicio_seg)}
        className={cn(
          'flex w-full flex-col gap-0.5 rounded-ladrilho border border-transparent px-2 py-1.5 text-left transition-colors duration-150 hover:bg-vidro-2 motion-reduce:transition-none',
          'aria-[current=true]:border-iris-fio aria-[current=true]:bg-iris-suave',
          FOCO,
        )}
      >
        <span className="flex w-full justify-between gap-2 font-mono text-micro tabular-nums text-fg-3">
          <span>
            {tempoDaLive(assunto.inicio_seg)} – {tempoDaLive(assunto.fim_seg)}
          </span>
          <span>{duracaoDoAssunto(assunto)}</span>
        </span>
        <span className={cn('text-pequeno', assunto.sem_fala ? 'text-fg-3' : 'font-semibold text-fg')}>
          {assunto.titulo}
        </span>
        {assunto.resumo ? <span className="text-pequeno text-fg-2">{assunto.resumo}</span> : null}
        {assunto.tema_sugerido ? (
          <span className="text-micro text-fg-3">Tema sugerido: {assunto.tema_sugerido}</span>
        ) : null}
      </button>
    </li>
  );
}
