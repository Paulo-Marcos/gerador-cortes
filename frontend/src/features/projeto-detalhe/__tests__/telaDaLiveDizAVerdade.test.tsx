import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import type { StatusExportCorte } from '@/types/models';
import { ActionBar } from '@/upgrade/ActionBar';
import { trilhaDaLive } from '@/upgrade/trilhaDaLive';
import type { Chrome } from '@/upgrade/UpgradeChrome';

// A varredura da tela da live no navegador: a página inteira com o hook de verdade, só as
// fronteiras trocadas (queries, chrome). O que se lê é o que o operador lê.

const h = vi.hoisted(() => ({
  projeto: undefined as unknown,
  cortes: undefined as unknown,
  exportados: [] as unknown[],
  falhou: false,
  chrome: undefined as unknown,
  reiniciar: vi.fn(),
  progresso: null as unknown,
}));

vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: (chrome: unknown) => {
    h.chrome = chrome;
  },
}));
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: vi.fn() }) }));
vi.mock('@/features/projetos/useProjetos', async (original) => ({
  ...(await original<typeof import('@/features/projetos/useProjetos')>()),
  useReiniciarLive: () => ({ mutate: h.reiniciar, isPending: false }),
}));
const mutacao = () => ({ mutate: vi.fn(), isPending: false });
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', () => ({
  useProjeto: () => ({ data: h.projeto, isError: h.falhou, refetch: vi.fn() }),
  useExportStatus: () => ({ data: { cortes: h.exportados }, refetch: vi.fn() }),
  useProjetoProgressoWS: () => h.progresso,
  useAbrirPastaProjeto: mutacao,
  useAbrirPasta: mutacao,
  useRefazerTranscricao: mutacao,
  useAnalisarDesviosTodos: () => ({ disparar: vi.fn(), disparado: false }),
  useUploadYouTube: mutacao,
  useMarcarPublicadoYouTube: mutacao,
  useLiberarPublicacao: mutacao,
}));
vi.mock('@/features/editor/useCortes', async (original) => ({
  ...(await original<typeof import('@/features/editor/useCortes')>()),
  useCortesProjeto: () => ({
    data: h.cortes,
    isError: h.falhou,
    error: h.falhou ? new Error('sem resposta') : null,
    refetch: vi.fn(),
  }),
  useReordenarCortes: mutacao,
  useAprovar: mutacao,
  useAtualizarCorte: mutacao,
}));
vi.mock('@/features/diarizacao/useDiarizacao', () => ({ useAnaliseClaudeEmAndamento: () => false }));
vi.mock('@/hooks/useWarmupWaveforms', () => ({ useWarmupWaveforms: () => undefined }));
vi.mock('@/features/channels/useChannels', () => ({ useCanais: () => ({ data: { canais: [] } }) }));
vi.mock('@/features/editor/AdicionarCorteModal', () => ({ AdicionarCorteModal: () => null }));
vi.mock('@/features/projeto-detalhe/AnaliseIaModal', () => ({ AnaliseIaModal: () => null }));
vi.mock('@/features/projeto-detalhe/AuditoriaAnaliseModal', () => ({ AuditoriaAnaliseModal: () => null }));
vi.mock('@/features/projeto-detalhe/PublicarMassaModal', () => ({ PublicarMassaModal: () => null }));
vi.mock('@/features/projeto-detalhe/PublicarTiktokModal', () => ({ PublicarTiktokModal: () => null }));

const { default: WorkspaceProjetoPage } = await import('../WorkspaceProjetoPage');
const { BancadaChrome } = await import('@/features/editor/BancadaChrome');

const live = (campos: Record<string, unknown> = {}) => ({
  id: 'p1',
  status: 'analisado',
  arquivos_limpos: false,
  arquivo_video_path: 'video.mkv',
  titulo_live: 'Live',
  duracao_segundos: 3600,
  ...campos,
});

beforeEach(() => {
  h.projeto = live();
  h.cortes = [];
  h.exportados = [];
  h.falhou = false;
  h.chrome = undefined;
  h.progresso = null;
  h.reiniciar.mockReset();
});

const envolver = (no: React.ReactNode) =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={['/projetos/p1']}>
        <Routes>
          <Route path="/projetos/:id" element={no} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

/** A página com o rodapé: o que está à vista. */
function tela() {
  const pagina = envolver(<WorkspaceProjetoPage />);
  const chrome = h.chrome as Chrome;
  const rodape = chrome.barra ? renderToStaticMarkup(<ActionBar barra={chrome.barra} />) : '';
  return { pagina, rodape, chrome };
}

const corte = (id: string, numero: number, status = 'processado') => ({
  id, numero, status, titulo_proposto: id, is_fire: false,
  inicio_seg: numero * 300, fim_seg: numero * 300 + 60, inicio_hms: '00:00:00', fim_hms: '00:01:00',
});
const exportado = (id: string, numero: number, campos: Partial<StatusExportCorte> = {}) => ({
  ...statusExportPendente({ corte_id: id, numero, titulo: id }),
  ...campos,
});
const PRONTO = { video_pronto: true, thumbnail_pronta: true, titulo_youtube: 'T', pronto_publicar: true };
const enviado = (data = '') => ({ ...PRONTO, youtube_url_publicado: 'https://youtu.be/x', youtube_scheduled_at: data });

describe('os cortes agendados', () => {
  it('o resumo conta um no ar e um agendado, e não dois no ar', () => {
    h.cortes = [corte('a', 1), corte('b', 2)];
    h.exportados = [exportado('a', 1, enviado('2020-01-01T15:00:00Z')), exportado('b', 2, enviado('2999-01-01T15:00:00Z'))];
    const { pagina } = tela();
    expect(pagina).toContain('1 no ar · +1 agendado ·');
    expect(pagina).toContain('>Agendado<');
  });
});

describe('a live que falhou', () => {
  beforeEach(() => {
    h.projeto = live({ status: 'erro', erro_msg: 'O YouTube recusou o download (HTTP 403).', arquivo_video_path: null });
  });

  it('mostra o motivo e o Reiniciar', () => {
    const { pagina } = tela();
    expect(pagina).toContain('O preparo desta live falhou');
    expect(pagina).toContain('O YouTube recusou o download (HTTP 403).');
    expect(pagina).toContain('Reiniciar a live');
  });

  it('não afirma que o bruto está em disco nem oferece analisar', () => {
    const { pagina, rodape } = tela();
    expect(pagina).toContain('vídeo ainda não baixado');
    expect(pagina + rodape).not.toContain('bruto guardado em disco');
    expect(pagina + rodape).not.toContain('Analisar com a IA');
    expect(rodape).toContain('Live com erro');
  });

  it('se ela já tinha o vídeo, o resumo diz que ele está em disco', () => {
    h.projeto = live({ status: 'erro', erro_msg: 'x' });
    expect(tela().pagina).toContain('bruto guardado em disco');
  });

  it('retomada pela transcrição no computador, o quadro sai enquanto a barra anda', () => {
    // O backend só tira a live de `erro` quando ela termina.
    h.progresso = { status: 'transcrevendo', progresso: 30 };
    const { pagina, rodape } = tela();
    expect(pagina).toContain('Transcrevendo');
    expect(pagina).not.toContain('O preparo desta live falhou');
    expect(pagina).not.toContain('Reiniciar a live');
    expect(rodape).toContain('Preparando a live…');

    h.progresso = { status: 'erro', mensagem: 'x' };
    expect(tela().pagina).toContain('O preparo desta live falhou');
  });

  it('a live sem erro não mostra o quadro', () => {
    h.projeto = live();
    expect(tela().pagina).not.toContain('O preparo desta live falhou');
  });
});

describe('a live que ainda não pode ser analisada', () => {
  it.each(['pendente', 'baixando', 'transcrevendo'])('%s: o centro espera junto com o rodapé', (status) => {
    h.projeto = live({ status, arquivo_video_path: null });
    const { pagina, rodape } = tela();
    expect(rodape).toContain('Preparando a live…');
    expect(pagina).toContain('Os cortes vêm depois do download e da transcrição');
    expect(pagina).not.toContain('Analisar com a IA');
  });

  it('pronta para analisar, o centro oferece', () => {
    h.projeto = live({ status: 'pronto' });
    expect(tela().pagina).toContain('Analisar com a IA');
  });
});

describe('com a API fora do ar', () => {
  it('a tela diz que não tem os dados, e não que há 0 cortes', () => {
    h.projeto = undefined;
    h.cortes = undefined;
    h.falhou = true;
    const { pagina, chrome } = tela();
    expect(pagina).toContain('sem os dados da live');
    expect(pagina).not.toMatch(/\b0 cortes|nenhum corte|bruto guardado/i);
    expect(chrome.estado).toBeUndefined();
  });

  it('enquanto carrega, também não conta', () => {
    h.projeto = undefined;
    h.cortes = undefined;
    const { pagina } = tela();
    expect(pagina).toContain('Carregando os cortes…');
    expect(pagina).not.toMatch(/\b0 cortes/);
  });
});

describe('"prontos" é uma conta só', () => {
  // Um no ar que perdeu a capa: já passou pela Revisão, e o `pronto_publicar` dele é falso.
  beforeEach(() => {
    h.cortes = [corte('a', 1), corte('b', 2), corte('c', 3, 'aprovado')];
    h.exportados = [
      exportado('a', 1, PRONTO),
      exportado('b', 2, { ...enviado(), thumbnail_pronta: false, pronto_publicar: false }),
      exportado('c', 3),
    ];
  });

  it('mapa, coluna dos cortes e etapa Revisão dão o mesmo número', () => {
    const { pagina, chrome } = tela();
    expect(pagina).toContain('3 cortes · 2 prontos');
    // A mesma palavra não volta com outra conta: o chip diz o que falta para o lote.
    expect(chrome.estado?.texto).toBe('lote: falta 1 de 2');

    const dados = { statusDoProjeto: 'analisado', arquivosLimpos: false, cortes: h.cortes, exportados: h.exportados };
    const etapas = trilhaDaLive('projeto', 'p1', null, dados as Parameters<typeof trilhaDaLive>[3]);
    expect(JSON.stringify(etapas.find((e) => e.id === 'revisao'))).toContain('2 de 3 prontos');

    const nada = () => undefined;
    envolver(
      <BancadaChrome
        projetoId="p1" tituloLive="Live" cortes={h.cortes as never} corte={(h.cortes as never[])[0]}
        exportStatus={h.exportados as never} caminhoDoCorte={() => '/'} sub="" fire={false} sujo={false}
        salvando={false} brutoPronto brutoOcupado={false} onToggleFire={nada} onAprovar={nada}
      />,
    );
    expect((h.chrome as Chrome).lista?.resumo).toBe('3 · 2 prontos');
  });
});
