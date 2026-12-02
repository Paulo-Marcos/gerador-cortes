import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { flushSync } from 'react-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { exportStatusKey } from '@/shared/chavesDeCache';
import { useCapaDaLinha } from '../useCapaDaLinha';

// D-1258 · O mesmo defeito do D-1235, agora no `useHoraDaLeitura` (que a capa da linha
// usa como versão). Uma leitura nova do status de export chega no mesmo gesto em que outra
// parte da tela cria uma consulta: a capa redesenha com a hora nova, mas o React só guarda
// essa hora no commit. Criar a consulta avisa o cache no meio do render da outra parte; se
// o hook ouve o cache direto, o React compara com a hora antiga, acha que mudou e manda
// redesenhar a capa ali ("Cannot update a component while rendering a different component").
// O `flushSync` junta as duas atualizações num render só, como faz um clique.

/** A linha do projeto: só lê a capa versionada, sem desenhar. */
function CapaDaLinha() {
  useCapaDaLinha('p1', 'thumb.jpg');
  return null;
}

const outra = { trocar: (_chave: string): void => undefined };

/** Outra parte da tela: cria a consulta da chave que tiver, no render (como o `useQuery`). */
function OutraParte() {
  const [chave, setChave] = useState('a');
  outra.trocar = setChave;
  useQuery({ queryKey: ['outra-parte', chave], queryFn: () => new Promise(() => undefined) });
  return null;
}

let limpar: () => Promise<void> = async () => undefined;
afterEach(async () => {
  await limpar();
  vi.restoreAllMocks();
});

describe('D-1258 · a hora da leitura não atualiza a capa durante o render de outro componente', () => {
  it('chega leitura nova enquanto outra consulta nasce, e o React não acusa', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const montado = montar(
      <QueryClientProvider client={qc}>
        <CapaDaLinha />
        <OutraParte />
      </QueryClientProvider>,
    );
    limpar = montado.limpar;
    await assentar();
    const erro = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    flushSync(() => {
      qc.setQueryData(exportStatusKey('p1'), { status: 'pronto' }, { updatedAt: Date.now() + 1_000 });
      outra.trocar('b');
    });
    await assentar();
    expect(qc.getQueryCache().find({ queryKey: ['outra-parte', 'b'] })).toBeDefined(); // a consulta nasceu de fato
    const noRender = erro.mock.calls.filter((args) => String(args[0]).includes('while rendering a different component'));
    expect(noRender).toEqual([]);
  });
});
