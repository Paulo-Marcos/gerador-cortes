import { QueryClient, type Query } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';

// RN-57: a falta de permissão é uma pendência do canal. Análises a mostra enquanto durar, leva
// ao botão que resolve e a esquece sozinha depois.

const h = vi.hoisted(() => ({ status: vi.fn(), notify: vi.fn(), resposta: {} as unknown, guardado: { data: undefined as unknown, isLoading: false } }));

vi.mock('../api', () => ({ analisesApi: { obterYoutubeStatsStatus: h.status, telemetriaCortesCsvUrl: () => '' } }));
vi.mock('../useAnalises', async (original) => ({
  ...(await original<typeof import('../useAnalises')>()),
  useYoutubeStatsStatus: () => h.guardado,
  useLevantamentoDuracao: () => ({ data: [], isLoading: false }),
  useLevantamentoTitulo: () => ({ data: [], isLoading: false }),
  useSincronizarYoutube: () => ({ mutate: (_: unknown, o: { onSuccess: (r: unknown) => void }) => o.onSuccess(h.resposta), isPending: false }),
}));
vi.mock('@/components/ui/toaster', async (original) => ({
  ...(await original<typeof import('@/components/ui/toaster')>()),
  useToast: () => ({ notify: h.notify }),
}));
vi.mock('../useLlmCalls', () => ({ useLlmCalls: () => ({ data: { chamadas: [] } }) }));
vi.mock('../PropostaFinalTab', () => ({ PropostaFinalTab: () => null }));
vi.mock('../ErrosDoRoboNaPublicacao', () => ({ ErrosDoRoboNaPublicacao: () => null }));
vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));

import { AnalisesPage } from '../AnalisesPage';
import { statusDoYoutube } from '../useAnalises';
import { YoutubeDesempenhoTab } from '../YoutubeDesempenhoTab';

const falha = (precisa_reautorizar: boolean) => ({ mensagem: 'motivo do backend', precisa_reautorizar, em: '2026-12-22T10:00:00' });
const comFalha = (f: unknown) => ({ total: 1, com_corte: 0, sincronizado_em: null, stale: true, videos: [], falha: f });

const desenhar = (tela: React.ReactNode) =>
  renderToStaticMarkup(
    <MemoryRouter>
      <ToastProvider>{tela}</ToastProvider>
    </MemoryRouter>,
  );

beforeEach(() => {
  h.status.mockReset();
  h.notify.mockReset();
});

describe('o aviso em Análises', () => {
  it('a pendência leva à conexão, em Configurações', () => {
    h.guardado = { data: comFalha(falha(true)), isLoading: false };
    const html = desenhar(<YoutubeDesempenhoTab />);
    expect(html).toContain('motivo do backend');
    expect(html).toMatch(/<a[^>]*href="\/canais"[^>]*>Abrir a conexão do YouTube/);
  });

  it('falha que reconectar não resolve não manda para lá', () => {
    h.guardado = { data: comFalha(falha(false)), isLoading: false };
    const html = desenhar(<YoutubeDesempenhoTab />);
    expect(html).toContain('A sincronização falhou');
    expect(html).not.toContain('href="/canais"');
  });

  it('o ponto da aba diz o que se espera do operador', () => {
    h.guardado = { data: comFalha(falha(true)), isLoading: false };
    expect(desenhar(<AnalisesPage />)).toContain('o YouTube precisa ser reconectado');
    h.guardado = { data: comFalha(null), isLoading: false };
    expect(desenhar(<AnalisesPage />)).not.toContain('precisa ser reconectado');
  });
});

describe('sincronizar pelo botão', () => {
  it.each([
    [true, 'warning'],
    [false, 'error'],
  ])('com precisa_reautorizar=%s o recado sai no tom %s', async (precisa_reautorizar, tone) => {
    h.guardado = { data: comFalha(null), isLoading: false };
    h.resposta = { status: 'erro', mensagem: 'motivo', precisa_reautorizar };
    const tela = montarComElementos(
      <MemoryRouter>
        <YoutubeDesempenhoTab />
      </MemoryRouter>,
    );
    await assentar();
    const botao = tela.achar((n) => n.nodeName === 'BUTTON' && n.textContent.includes('Sincronizar'))[0];
    await tela.disparar(botao, 'onClick');
    expect(h.notify).toHaveBeenCalledWith('motivo', { tone });
    await tela.limpar();
  });
});

describe('o aviso some sozinho', () => {
  const DURACAO = ['analises', 'youtube-duracao-retencao'];

  it('pergunta de novo só enquanto houver o que reconectar', () => {
    const { refetchInterval } = statusDoYoutube(new QueryClient());
    const intervalo = refetchInterval as unknown as (q: Query) => number | false;
    const com = (f: unknown) => intervalo({ state: { data: comFalha(f) } } as unknown as Query);
    expect(com(falha(true))).toBeGreaterThan(0);
    expect(com(falha(false))).toBe(false);
    expect(com(null)).toBe(false);
  });

  it('resolvida a pendência, os levantamentos de antes se refazem', async () => {
    const qc = new QueryClient();
    qc.setQueryData(DURACAO, []);
    const perguntar = () => qc.fetchQuery({ ...statusDoYoutube(qc), staleTime: 0 });

    h.status.mockResolvedValue(comFalha(falha(true)));
    await perguntar();
    expect(qc.getQueryState(DURACAO)?.isInvalidated).toBe(false);

    h.status.mockResolvedValue(comFalha(null));
    await perguntar();
    expect(qc.getQueryState(DURACAO)?.isInvalidated).toBe(true);
  });
});
