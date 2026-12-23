import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';

// RN-57: o cartão distingue "conectado" de "conectado, mas sem a permissão de estatísticas",
// e a ação que resolve está nele.

const h = vi.hoisted(() => ({ conectar: vi.fn(), status: vi.fn() }));

vi.mock('@/features/channels/api/canais', async (original) => ({
  ...(await original<typeof import('../api/canais')>()),
  youtubeAuthApi: { status: h.status, conectar: h.conectar, desconectar: vi.fn() },
}));
vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));
vi.mock('@/upgrade/AparenciaDaCasca', () => ({ AparenciaDaCasca: () => null }));
vi.mock('@/features/settings', () => ({ AppSettingsControls: () => null, ModelosDeIa: () => null, NomeDoOperador: () => null }));
vi.mock('../PreRequisitosSection', () => ({ PreRequisitosSection: () => null }));
vi.mock('../ChannelThemeSection', () => ({ ChannelThemeSection: () => null }));
vi.mock('../EdicaoDoPalco', () => ({ PalcoComponentesSection: () => null }));
vi.mock('../FaixaDoShortSection', () => ({ FaixaDoShortSection: () => null }));
vi.mock('../MotivosDeExclusaoSection', () => ({ MotivosDeExclusaoSection: () => null }));
vi.mock('@/features/capa-chatgpt/CapaChatgptSection', () => ({ CapaChatgptSection: () => null }));
vi.mock('@/features/capa-chatgpt/EstiloDaCapaSection', () => ({ EstiloDaCapaSection: () => null }));

import { ChannelsPage } from '../ChannelsPage';
import { ConexaoDoYoutube } from '../ConexaoDoYoutube';
import type { YoutubeAuthStatus } from '../api/canais';

const status = (trocas: Partial<YoutubeAuthStatus> = {}): YoutubeAuthStatus => ({
  conectado: true,
  canal_titulo: 'Meu canal',
  cliente_configurado: true,
  client_secrets_destino: 'client_secrets.json',
  fluxo_em_andamento: false,
  erro: null,
  sem_permissao_de_estatisticas: false,
  ...trocas,
});

const desenhar = (trocas?: Partial<YoutubeAuthStatus>) =>
  renderToStaticMarkup(<ConexaoDoYoutube youtube={status(trocas)} busy={false} onChecar={() => {}} />);

/** A tag de abertura do botão com o rótulo. */
const botao = (html: string, rotulo: string) =>
  html.match(/<button[^>]*>(?:(?!<\/button>).)*<\/button>/g)?.find((b) => b.includes(rotulo));

describe('os estados da conexão', () => {
  it('conectado com tudo: só o título e "Desconectar"', () => {
    const html = desenhar();
    expect(html).toContain('YouTube conectado');
    expect(html).toContain('Meu canal');
    expect(html).not.toContain('Sem estatísticas');
    expect(html).not.toContain('Reconectar');
    expect(botao(html, 'Desconectar')).toBeDefined();
  });

  it('sem a permissão: diz o que funciona, o que não, e oferece reconectar', () => {
    const html = desenhar({ sem_permissao_de_estatisticas: true });
    expect(html).toContain('YouTube conectado');
    expect(html).toContain('Sem estatísticas');
    expect(html).toContain('Publicar vídeos funciona.');
    expect(html).toContain('falta a permissão de estatísticas');
    expect(botao(html, 'Reconectar YouTube')).not.toContain('disabled=""');
    expect(botao(html, 'Desconectar')).toBeDefined();
    expect(html).not.toContain('Como conectar o YouTube');
    expect(html).not.toMatch(/token|escopo|analytics|auth_youtube/i);
  });

  it('sem a permissão e sem o client_secrets: o botão desliga e o passo a passo aparece', () => {
    const html = desenhar({ sem_permissao_de_estatisticas: true, cliente_configurado: false });
    expect(botao(html, 'Reconectar YouTube')).toContain('disabled=""');
    expect(html).toContain('<details open');
  });

  it('desconectado: conecta, sem falar de estatísticas', () => {
    const html = desenhar({ conectado: false, canal_titulo: '' });
    expect(html).toContain('YouTube desconectado');
    expect(botao(html, 'Conectar YouTube')).toBeDefined();
    expect(botao(html, 'Desconectar')).toBeUndefined();
    expect(html).not.toContain('Sem estatísticas');
  });

  it('login em andamento: trava os botões e diz o que fazer se a janela fechou', () => {
    const html = desenhar({ sem_permissao_de_estatisticas: true, fluxo_em_andamento: true });
    expect(html).toContain('Aguardando login no navegador');
    expect(html).toContain('Fechou a janela do Google?');
    expect(botao(html, 'Reconectar YouTube')).toContain('disabled=""');
    expect(botao(html, 'Desconectar')).toContain('disabled=""');
  });

  it('login que falhou diz que a conexão anterior vale, só quando ela existe', () => {
    const erro = 'O acesso não foi autorizado na tela do Google.';
    expect(desenhar({ erro })).toContain(erro);
    expect(desenhar({ erro })).toContain('continua valendo');
    expect(desenhar({ erro, conectado: false })).not.toContain('continua valendo');
  });
});

describe('reconectar pela tela de Configurações', () => {
  let tela: ReturnType<typeof montarComElementos>;
  afterEach(async () => {
    await tela.limpar();
    vi.unstubAllGlobals();
  });

  it('o clique pede o login, e o aviso guardado em Análises deixa de valer', async () => {
    vi.stubGlobal('addEventListener', () => undefined);
    vi.stubGlobal('removeEventListener', () => undefined);
    h.status.mockResolvedValue(status({ sem_permissao_de_estatisticas: true }));
    h.conectar.mockResolvedValue({ status: 'iniciado', mensagem: 'Login iniciado' });
    const paleta = { primaria: '', secundaria: '', acento: '' };
    const canal = { id: 'c1', handle: '', nome: 'Canal', credito: '', youtube_channel_id: '', paleta, ativo: true };
    const qc = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
    qc.setQueryData(['canais'], { canais: [canal], ativo: 'c1' });
    qc.setQueryData(['analises', 'youtube-status'], { falha: {} });
    const roteador = createMemoryRouter([{ path: '/canais', element: <ChannelsPage /> }], { initialEntries: ['/canais'] });
    tela = montarComElementos(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <RouterProvider router={roteador} />
        </ToastProvider>
      </QueryClientProvider>,
    );
    await assentar();

    const reconectar = tela.achar((n) => n.nodeName === 'BUTTON' && n.textContent.includes('Reconectar YouTube'))[0];
    await tela.disparar(reconectar, 'onClick');
    await assentar();

    expect(h.conectar).toHaveBeenCalledTimes(1);
    expect(qc.getQueryState(['analises', 'youtube-status'])?.isInvalidated).toBe(true);
    roteador.dispose();
  });
});
