import type { ReactNode } from 'react';
import { Panel, PanelResizeHandle } from 'react-resizable-panels';
import { useModoFocoAtivo } from '@/upgrade/useModoFoco';
import { usePisoDoPainelLateral } from './pisoDoPainelLateral';

/** O painel lateral da Pós (abas Cenas e Layout), com o piso em px da D-1077, e a alça dele.
 *  O `id` fixo deixa a chave do layout salvo independente do mínimo.
 *  Issue 563: no modo foco ele fica ESCONDIDO, e não desmontado: o rascunho de cena ou de
 *  layout ainda não salvo mora dentro dele, e o Ctrl+S o alcança pela ref. */
export function PainelLateralComPiso({ grupoId, children }: { grupoId: string; children: ReactNode }) {
  const piso = usePisoDoPainelLateral(grupoId);
  const foco = useModoFocoAtivo();
  return (
    <>
      <PanelResizeHandle
        disabled={foco}
        className={
          foco
            ? 'hidden'
            : 'w-1 bg-fio transition-colors duration-150 hover:bg-iris-fio motion-reduce:transition-none'
        }
      />
      <Panel id="editor-fase2-lateral" defaultSize={30} minSize={piso} order={2} className={foco ? 'hidden' : undefined}>
        {children}
      </Panel>
    </>
  );
}
