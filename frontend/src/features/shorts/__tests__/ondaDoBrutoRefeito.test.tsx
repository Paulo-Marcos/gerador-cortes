import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { useEffect } from 'react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { assentar } from '@/features/editor/__tests__/domMinimo';
import { montarComFoco } from '@/features/editor/__tests__/domComFoco';
import type { ShortSugerido } from '../shortsApi';

// A onda ficava em cache para sempre: refeito o bruto, a régua seguia com a onda do arquivo
// antigo ao lado do vídeo novo. Agora cada visita à tela a relê, e onda nova é régua nova.

const h = vi.hoisted(() => ({ picos: [] as number[], pedidos: 0, montadas: [] as number[][] }));
vi.mock('../ReguaDeOnda', () => ({
  ReguaDeOnda: ({ picos }: { picos: number[] }) => {
    // eslint-disable-next-line react-hooks/exhaustive-deps -- conta as montagens, não as trocas
    useEffect(() => void h.montadas.push(picos), []);
    return null;
  },
}));

const { shortsApi } = await import('../shortsApi');
const { PainelDaRegua } = await import('../PainelDaRegua');
const SHORT = { id: 's1', inicio_seg: 1, fim_seg: 9, status: 'sugerido' } as unknown as ShortSugerido;
let cliente: QueryClient;

async function visitar() {
  const { limpar } = montarComFoco(
    <QueryClientProvider client={cliente}>
      <MemoryRouter>
        <PainelDaRegua
          corteId="c1"
          duracaoRegua={10}
          shorts={[SHORT]}
          emQuadro={SHORT}
          video={{ current: null }}
          tempoAtual={0}
          temBruto
          onSeek={() => undefined}
          onBordas={() => undefined}
          onSegmentos={() => undefined}
          onSelecionar={() => undefined}
        />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await assentar();
  await assentar();
  await limpar();
}

beforeEach(() => {
  cliente = new QueryClient();
  Object.assign(h, { picos: [0, 1], pedidos: 0, montadas: [] });
  vi.spyOn(shortsApi, 'picosDoBruto').mockImplementation(async () => {
    h.pedidos += 1;
    return { corte_id: 'c1', offset_sec: 0, duration_sec: 10, sample_rate: 8000, points: 2, peaks: [...h.picos], cached: h.pedidos > 1 };
  });
});
afterEach(() => {
  cliente.clear();
  vi.restoreAllMocks();
});

it('refeito o bruto, a visita seguinte desenha a onda nova', async () => {
  await visitar();
  h.picos = [1, 0];
  await visitar();
  expect(h.montadas.at(-1)).toEqual([1, 0]);
});

it('com o mesmo bruto, a régua não se monta duas vezes na visita', async () => {
  await visitar();
  await visitar();
  expect(h.pedidos).toBe(2);
  expect(h.montadas).toEqual([
    [0, 1],
    [0, 1],
  ]);
});
