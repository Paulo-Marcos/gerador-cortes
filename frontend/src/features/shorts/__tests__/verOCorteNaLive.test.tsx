import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import { juntarNoMais } from '@/upgrade/apertoDaBarra';
import type { ScreenAction } from '@/upgrade/ScreenHeader';
import type { FireComBruto } from '../shortsApi';

// As migalhas do Fire (D-1051) sabem o caminho até a linha do corte, mas a linha do topo não
// as desenha: nenhuma das duas telas tinha onde clicar para chegar à live. A ação do cabeçalho
// é esse caminho, e este teste a clica nas duas.

const h = vi.hoisted(() => ({
  acoes: [] as unknown[],
  fires: undefined as unknown,
  navegar: vi.fn(),
}));

vi.mock('react-router-dom', async (original) => ({
  ...(await original<typeof import('react-router-dom')>()),
  useNavigate: () => h.navegar,
}));
vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: (chrome: { acoes?: unknown[] }) => {
    h.acoes = chrome.acoes ?? [];
  },
}));
vi.mock('../useFires', async (original) => ({
  ...(await original<typeof import('../useFires')>()),
  useFires: () => ({ data: h.fires, isLoading: false, isError: false }),
}));

const { default: WorkspaceDoFirePage } = await import('../WorkspaceDoFirePage');
const { FireChrome } = await import('../FireDetalhePage');

const FIRE = {
  corte_id: 'c9',
  numero: 9,
  titulo: 'Fire',
  projeto_id: 'p1',
  projeto_titulo: 'Live',
  duracao_seg: 60,
  finalizado_em: null,
  shorts: { sugerido: 0, aprovado: 1, renderizado: 0, rejeitado: 0, total: 1 },
  redes: [],
} as unknown as FireComBruto;

function montar(tela: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } });
  renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <TooltipProvider>
          <MemoryRouter initialEntries={['/shorts/c9']}>
            <Routes>
              <Route path="/shorts/:corteId" element={tela} />
            </Routes>
          </MemoryRouter>
        </TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
  return h.acoes as ScreenAction[];
}

const VER = 'Ver o corte na live';
const TELAS: [string, (fire: FireComBruto | undefined) => ReactNode, string][] = [
  ['Curadoria', (fire) => <FireChrome corteId="c9" fire={fire} estado="parado" />, 'Prateleira'],
  ['Prateleira', () => <WorkspaceDoFirePage />, 'Voltar à edição'],
];

beforeEach(() => {
  h.acoes = [];
  h.fires = { fires: [FIRE] };
  h.navegar.mockClear();
});

describe.each(TELAS)('%s do Fire · ver o corte na live', (_nome, tela, vizinha) => {
  it('o clique leva à linha do corte na live', () => {
    montar(tela(FIRE)).find((a) => a.texto === VER)?.onClick?.();
    expect(h.navegar).toHaveBeenCalledExactlyOnceWith('/projetos/p1?corte=c9');
  });

  it('é um caminho a mais: não toma o destaque nem o lugar da ação que já existia', () => {
    const acoes = montar(tela(FIRE));
    expect(acoes.map((a) => a.texto)).toEqual([VER, vizinha]);
    expect(acoes.every((a) => !a.forte)).toBe(true);
  });

  it('com a barra apertada, continua alcançável dentro do Mais', () => {
    const [mais] = juntarNoMais(montar(tela(FIRE)));
    expect(mais.menu?.map((i) => i.label)).toEqual([VER, vizinha]);
  });

  it('enquanto o Fire não chegou, não oferece um link sem destino', () => {
    h.fires = undefined;
    expect(montar(tela(undefined)).map((a) => a.texto)).toEqual([vizinha]);
  });
});
