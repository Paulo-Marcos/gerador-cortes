import { useEffect, useRef, type DragEvent } from 'react';
import { Field } from '@/components/ui/field';
import { IconButton } from '@/components/ui/icon-button';
import { Select } from '@/components/ui/select';
import { Textarea } from '@/components/ui/textarea';
import { cn } from '@/lib/utils';
import { Icon } from '@/upgrade/Icon';
import { Fala } from '../Fala';
import { OrigemDaPassagem, temposDaPassagem } from '../OrigemDaPassagem';
import type { ItemDaMontagem, PapelDaPassagem } from './montagensApi';
import { PAPEIS, TAMANHO_DA_PERGUNTA } from './regrasDaMontagem';
import { SemVideo } from './SemVideo';

export type Sentido = 'subir' | 'descer';

interface ItemDoVideoProps {
  item: ItemDaMontagem;
  posicao: number;
  total: number;
  semVideo: boolean;
  /** Acabou de andar por este botão: o foco volta a ele no lugar novo. */
  andou: { sentido: Sentido } | null;
  arrastando: boolean;
  alvo: boolean;
  onMudar: (mudanca: Partial<Pick<ItemDaMontagem, 'pergunta' | 'papel'>>) => void;
  onAndar: (sentido: Sentido) => void;
  onTirar: () => void;
  onPegar: () => void;
  onPassarPorCima: () => void;
  onSoltarAqui: () => void;
  onLargar: () => void;
}

/** Uma passagem no vídeo: onde entra, que pergunta responde e o que faz na história. */
export function ItemDoVideo({ item, posicao, total, semVideo, andou, arrastando, alvo, onMudar, ...gestos }: ItemDoVideoProps) {
  const cartao = useRef<HTMLLIElement>(null);
  const subir = useRef<HTMLButtonElement>(null);
  const descer = useRef<HTMLButtonElement>(null);
  const tempos = temposDaPassagem(item);

  useEffect(() => {
    if (!andou) return;
    const [usado, outro] = andou.sentido === 'subir' ? [subir, descer] : [descer, subir];
    // Na ponta da lista o botão usado se desliga, e o foco cairia na página.
    (usado.current?.disabled ? outro : usado).current?.focus();
  }, [andou]);

  const pegar = (e: DragEvent) => {
    e.dataTransfer.effectAllowed = 'move';
    // O Firefox só arrasta o que leva algum dado.
    e.dataTransfer.setData('text/plain', tempos);
    if (cartao.current) e.dataTransfer.setDragImage(cartao.current, 16, 16);
    gestos.onPegar();
  };

  return (
    <li
      ref={cartao}
      onDragOver={(e) => {
        e.preventDefault();
        gestos.onPassarPorCima();
      }}
      onDrop={(e) => {
        e.preventDefault();
        gestos.onSoltarAqui();
      }}
      className={cn(
        'flex flex-col gap-3 rounded-cartao border bg-vidro px-4 py-3',
        alvo && !arrastando ? 'border-iris' : 'border-fio',
        arrastando && 'opacity-50',
      )}
    >
      <div className="flex items-start gap-2">
        {/* Só a alça arrasta: com o cartão inteiro, selecionar o texto da pergunta o levaria junto. */}
        <span
          draggable
          onDragStart={pegar}
          onDragEnd={gestos.onLargar}
          title="Arraste para mudar a ordem"
          className="mt-0.5 flex-none cursor-grab text-fg-3"
        >
          <Icon name="grip-vertical" size={16} />
        </span>
        <span className="flex-none font-mono text-pequeno font-semibold tabular-nums text-fg">{posicao}</span>
        <OrigemDaPassagem passagem={item} className="flex-1" />
        <div className="flex flex-none items-center gap-1">
          <IconButton ref={subir} variant="fantasma" size="pq" aria-label={`Subir ${tempos}`} title="Subir" disabled={posicao === 1} onClick={() => gestos.onAndar('subir')}>
            <Icon name="arrow-up" />
          </IconButton>
          <IconButton ref={descer} variant="fantasma" size="pq" aria-label={`Descer ${tempos}`} title="Descer" disabled={posicao === total} onClick={() => gestos.onAndar('descer')}>
            <Icon name="arrow-down" />
          </IconButton>
          <IconButton variant="fantasma" size="pq" aria-label={`Tirar do vídeo ${tempos}`} title="Tirar do vídeo" onClick={gestos.onTirar}>
            <Icon name="x" />
          </IconButton>
        </div>
      </div>
      {semVideo ? <SemVideo url={item.url_da_live} /> : null}
      <Fala texto={item.fala} />
      <div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_220px]">
        <Field rotulo="Pergunta que esta passagem responde">
          <Textarea
            name="pergunta"
            placeholder="Vira capítulo no YouTube"
            rows={1}
            maxLength={TAMANHO_DA_PERGUNTA}
            className="min-h-[40px]"
            value={item.pergunta}
            onChange={(e) => onMudar({ pergunta: e.target.value })}
          />
        </Field>
        <Field rotulo="Papel na história">
          <Select
            name="papel"
            opcoes={PAPEIS}
            value={item.papel ?? 'nenhum'}
            onValueChange={(valor) => onMudar({ papel: valor === 'nenhum' ? null : (valor as PapelDaPassagem) })}
          />
        </Field>
      </div>
    </li>
  );
}
