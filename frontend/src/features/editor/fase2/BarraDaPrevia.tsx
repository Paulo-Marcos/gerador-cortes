import type { ReactNode } from 'react';
import { Button } from '@/components/ui/button';
import { Segmented } from '@/components/ui/segmented';
import { Icon } from '@/upgrade/Icon';

// D-1274: a barra de cima da prévia leva o que antes ficava embaixo do vídeo — o
// seletor "Com cenas · Só o vídeo" e o "Abrir no Remotion Studio" —, ao lado do
// tempo e da cena atual. Embaixo do vídeo não sobra barra: a altura vai para o quadro.

interface Props {
  cenasOcultas: boolean;
  onToggleRemotion?: () => void;
  onAbrirStudio: () => void;
  abrindoStudio: boolean;
  /** O tempo, a cena e o layout do instante: o trecho que assina o relógio. */
  children: ReactNode;
}

export function BarraDaPrevia({ cenasOcultas, onToggleRemotion, onAbrirStudio, abrindoStudio, children }: Props) {
  return (
    <div
      data-testid="barra-da-previa"
      className="flex items-center gap-2 border-b border-fio px-3 py-2"
    >
      <span className="shrink-0 text-linha text-fg">Prévia</span>
      {onToggleRemotion && (
        <span className="shrink-0" title="Mostrar cenas e layout, ou só o vídeo bruto (Ctrl+Alt+R)">
          <Segmented
            aria-label="O que a prévia mostra"
            value={cenasOcultas ? 'video' : 'cenas'}
            onValueChange={(v) => {
              if ((v === 'video') !== cenasOcultas) onToggleRemotion();
            }}
            opcoes={[
              { valor: 'cenas', rotulo: 'Com cenas' },
              { valor: 'video', rotulo: 'Só o vídeo' },
            ]}
          />
        </span>
      )}
      {/* Numa linha só: com a coluna estreita, é o texto do instante que encolhe, não os controles. */}
      <div className="flex min-w-0 flex-1 items-center justify-end gap-2 overflow-hidden whitespace-nowrap">
        {children}
      </div>
      <Button type="button" variant="fantasma" size="pq" className="shrink-0" onClick={onAbrirStudio} disabled={abrindoStudio}>
        {abrindoStudio ? <Icon name="loader-2" className="animate-spin" /> : <Icon name="external-link" />}
        Abrir no Remotion Studio
      </Button>
    </div>
  );
}
