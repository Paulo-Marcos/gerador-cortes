import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import type { Corte } from '@/types/models';
import { CorteLinhaAp } from '../CorteLinhaAp';
import { idDaLinha } from '../leituraDoMapa';

// Com o riscado fora da lista, a linha que recebeu o R já saiu da página quando o Desfazer é
// clicado. Aqui se prova que a linha entrega ao riscar um Desfazer que acha a linha nova
// (a regra do foco tem os testes dela em `focoDoCorteQueVolta`).

type ArgsDoRiscar = [Corte | undefined, readonly Corte[], string, (proximo: number) => void, (() => void)?];

const h = vi.hoisted(() => ({
  riscarCorte: vi.fn(),
  args: [] as unknown[],
}));

vi.mock('@/features/editor/useRiscarCorte', () => ({
  useRiscarCorte: (...args: unknown[]) => {
    h.args = args;
    return { riscarCorte: h.riscarCorte, bloqueio: null, riscando: false };
  },
}));
vi.mock('@/features/editor/useCortes', async (original) => ({
  ...(await original<typeof import('@/features/editor/useCortes')>()),
  useAprovar: () => ({ mutate: vi.fn() }),
  useAtualizarCorte: () => ({ mutate: vi.fn() }),
}));
vi.mock('@/upgrade/medidas', async (original) => ({
  ...(await original<typeof import('@/upgrade/medidas')>()),
  useJanelaMin: () => true,
}));
vi.mock('@/components/ui/overflow-menu', async (original) => ({
  ...(await original<typeof import('@/components/ui/overflow-menu')>()),
  OverflowMenu: () => null,
}));

afterEach(() => {
  vi.clearAllMocks();
  h.args = [];
});

type No = ReactElement<Record<string, unknown>>;
type Linha = { focus: () => void; nextElementSibling: unknown; previousElementSibling: unknown };

const CORTE = { id: 'c7', numero: 7, status: 'aprovado', inicio_seg: 0, fim_seg: 60, youtube_video_id: '' };

function desenhar(passo: (artigo: No) => void) {
  const props = {
    projetoId: 'p1',
    corte: CORTE as unknown as Corte,
    status: statusExportPendente({ corte_id: 'c7', numero: 7, titulo: 'Pedro II e a Igreja' }),
    podeSubir: true,
    podeDescer: true,
    reordenando: false,
    onMover: vi.fn(),
    onEnviarYoutube: vi.fn(),
    onInformarUrl: vi.fn(),
    onLiberarPublicacao: vi.fn(),
    enviando: false,
  };
  let primeiro = true;
  function Sonda() {
    const artigo = CorteLinhaAp(props) as No;
    if (primeiro) passo(artigo);
    primeiro = false;
    return artigo;
  }
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter>
          <Sonda />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
  return h.args as ArgsDoRiscar;
}

const linha = (seguinte: unknown, anterior: unknown): Linha => ({
  focus: vi.fn(),
  nextElementSibling: seguinte,
  previousElementSibling: anterior,
});

const teclar = (alvo: Linha) => (artigo: No) =>
  (artigo.props.onKeyDown as (e: unknown) => void)({
    key: 'r',
    metaKey: false,
    ctrlKey: false,
    altKey: false,
    preventDefault: vi.fn(),
    stopPropagation: vi.fn(),
    currentTarget: alvo,
    target: { closest: () => null },
  });

describe('CorteLinhaAp · o Desfazer com o riscado fora da lista', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('devolve o foco à linha nova do corte, e não à que saiu da página', () => {
    const antiga = { ...linha({ focus: vi.fn() }, null), isConnected: false };
    const nova = { focus: vi.fn() };
    const getElementById = vi.fn((_id: string) => nova);
    const [, , , , aoDesfazer] = desenhar(teclar(antiga));
    vi.stubGlobal('document', { getElementById });

    aoDesfazer!();

    expect(getElementById).toHaveBeenCalledWith(idDaLinha('c7'));
    expect(nova.focus).toHaveBeenCalledOnce();
    expect(antiga.focus).not.toHaveBeenCalled();
  });
});
