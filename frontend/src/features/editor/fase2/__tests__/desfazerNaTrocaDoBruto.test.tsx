import { useState } from 'react';
import { flushSync } from 'react-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { ShortcutBinding } from '@/shared/atalhos/shortcuts';
import type { Corte } from '@/types/models';
import { assentar, montar } from '../../__tests__/domMinimo';
import { criarRelogioDoPlayer } from '../relogioDoPlayer';

// RN-72 · as regiões estão no tempo do bruto: o que foi guardado ou desenhado sobre o
// anterior não pode ser aplicado como se fosse do novo.

const { salvar, atalhos } = vi.hoisted(() => ({
  salvar: vi.fn(),
  atalhos: { atuais: [] as ShortcutBinding[] },
}));
vi.mock('@/features/editor/useCortes', async (original) => ({
  ...(await original<object>()),
  useAtualizarCorte: () => ({ mutate: salvar }),
}));
vi.mock('@/shared/atalhos/shortcuts', async (original) => ({
  ...(await original<object>()),
  useShortcuts: (bindings: ShortcutBinding[]) => {
    atalhos.atuais = bindings;
  },
}));
vi.mock('@/shared/atalhos/shortcutsRegistry', async (original) => ({
  ...(await original<object>()),
  shortcutFromRegistry: (id: string, handler: () => void) => ({ id, handler }),
}));
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: vi.fn() }) }));
vi.mock('../useSegmentosDetectados', () => ({ useSegmentosDetectados: () => ({ segmentos: [] }) }));

const { comOBrutoDasRegioes } = await import('../../useCortes');
const { useEditorFase2 } = await import('../useEditorFase2');

const corteCom = (inicio: number, bruto: string) =>
  ({
    id: 'c1',
    projeto_id: 'p1',
    arquivo_clip_path: bruto,
    duracao_clip_seg: 60,
    layout_youtube: { regioes: [{ inicio, fim: inicio + 5, modo: 'full' }] },
  }) as unknown as Corte;

let trocar: (corte: Corte) => void;
function Tela() {
  const [corte, setCorte] = useState(() => corteCom(1, 'a.mkv'));
  trocar = setCorte;
  const [fixo] = useState(() => ({ relogio: criarRelogioDoPlayer(), onSeek: () => undefined, cenas: [] }));
  useEditorFase2({ ...fixo, corte } as unknown as Parameters<typeof useEditorFase2>[0]);
  return null;
}

const mostrar = async (corte: Corte) => {
  flushSync(() => trocar(corte));
  await assentar();
};
const ctrlZ = () =>
  (atalhos.atuais as unknown as { id: string; handler: () => void }[])
    .find((a) => a.id === 'pos.undoTimeline')!
    .handler();
const inicioRestaurado = () => salvar.mock.lastCall?.[0].layout_youtube.regioes[0].inicio;

let limpar: () => unknown = () => undefined;
beforeEach(async () => {
  salvar.mockClear();
  const cliente = new QueryClient({ defaultOptions: { queries: { enabled: false } } });
  ({ limpar } = montar(
    <QueryClientProvider client={cliente}>
      <Tela />
    </QueryClientProvider>,
  ));
  await assentar();
});
afterEach(async () => {
  await limpar();
});

describe('RN-72 · a tela na troca do bruto', () => {
  it('no mesmo bruto, o Ctrl+Z devolve a região de antes', async () => {
    await mostrar(corteCom(2, 'a.mkv'));
    ctrlZ();
    expect(inicioRestaurado()).toBe(1);
  });

  it('trocado o bruto, o Ctrl+Z não traz de volta região no tempo do anterior', async () => {
    await mostrar(corteCom(2, 'a.mkv'));
    await mostrar(corteCom(3, 'b.mkv'));
    ctrlZ();
    expect(salvar).not.toHaveBeenCalled();

    await mostrar(corteCom(4, 'b.mkv'));
    ctrlZ();
    expect(inicioRestaurado()).toBe(3);
  });

  it('manda as regiões com o bruto em que foram desenhadas, e só elas', () => {
    const corte = { arquivo_clip_path: 'a.mkv' } as Corte;
    expect(comOBrutoDasRegioes({ layout_youtube: { regioes: [] } }, corte)).toEqual({
      layout_youtube: { regioes: [], bruto_das_regioes: 'a.mkv' },
    });
    const semRegioes = { layout_youtube: { fundo: 'x' } };
    expect(comOBrutoDasRegioes(semRegioes, corte)).toBe(semRegioes);
  });
});
