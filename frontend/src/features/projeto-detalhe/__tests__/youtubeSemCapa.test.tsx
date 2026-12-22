import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import type { OverflowMenuItem } from '@/components/ui/overflow-menu';
import { TooltipProvider } from '@/components/ui/tooltip';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import { ErroDaApi } from '@/shared/api';
import type { StatusExportCorte } from '@/types/models';
import { maisDaLinha } from '../acoesDaLinha';
import { EnviarAoYoutubeDialog } from '../DialogosDaLinha';
import { faltaSoACapa } from '../envioSemCapa';

// RN-51 no vídeo longo: o corte a que só falta a capa ganha a saída no "⋯", a conferência
// avisa, e a recusa do backend vira pergunta em vez de aviso que some.

const h = vi.hoisted(() => ({ enviar: vi.fn(), notify: vi.fn(), cortes: [] as unknown[], exportados: [] as unknown[], menus: [] as OverflowMenuItem[][] }));
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/components/ui/toaster', async (original) => ({
  ...(await original<typeof import('@/components/ui/toaster')>()),
  useToast: () => ({ notify: h.notify }),
}));
vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: () => undefined,
}));
const PROJETO = { id: 'p1', status: 'analisado', arquivos_limpos: false, titulo_live: 'Live', duracao_segundos: 3600 };
const mutacao = () => ({ mutate: vi.fn(), isPending: false });
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', () => ({
  useProjeto: () => ({ data: PROJETO, refetch: vi.fn() }),
  useExportStatus: () => ({ data: { cortes: h.exportados }, refetch: vi.fn() }),
  useAbrirPasta: mutacao,
  useProjetoProgressoWS: () => ({}),
  useAbrirPastaProjeto: mutacao,
  useRefazerTranscricao: mutacao,
  useAnalisarDesviosTodos: () => ({ disparar: vi.fn(), disparado: false }),
  useUploadYouTube: () => ({ mutate: h.enviar, isPending: false }),
  useMarcarPublicadoYouTube: mutacao,
  useLiberarPublicacao: mutacao,
}));
vi.mock('@/features/editor/useCortes', async (original) => ({
  ...(await original<typeof import('@/features/editor/useCortes')>()),
  useCortesProjeto: () => ({ data: h.cortes, isError: false, error: null, refetch: vi.fn() }),
  useReordenarCortes: mutacao,
}));
vi.mock('@/features/diarizacao/useDiarizacao', () => ({ useAnaliseClaudeEmAndamento: () => false }));
vi.mock('@/hooks/useWarmupWaveforms', () => ({ useWarmupWaveforms: () => undefined }));
vi.mock('@/features/channels/useChannels', () => ({ useCanais: () => ({ data: { canais: [] } }) }));
vi.mock('../useHorarioSugerido', () => ({ useHorarioSugerido: () => ['', () => undefined] }));

vi.mock('@/features/editor/AdicionarCorteModal', () => ({ AdicionarCorteModal: () => null }));
vi.mock('../AnaliseIaModal', () => ({ AnaliseIaModal: () => null }));
vi.mock('../AuditoriaAnaliseModal', () => ({ AuditoriaAnaliseModal: () => null }));
vi.mock('../PublicarMassaModal', () => ({ PublicarMassaModal: () => null }));
vi.mock('../PublicarTiktokModal', () => ({ PublicarTiktokModal: () => null }));
vi.mock('../MapaDosCortes', () => ({ MapaDosCortes: () => null }));
// O menu de verdade só abre com o DOM; aqui ele guarda o que a linha lhe entregou.
vi.mock('@/components/ui/overflow-menu', async (original) => ({
  ...(await original<typeof import('@/components/ui/overflow-menu')>()),
  OverflowMenu: ({ items }: { items: OverflowMenuItem[] }) => {
    h.menus.push(items);
    return null;
  },
}));

const { default: WorkspaceProjetoPage } = await import('../WorkspaceProjetoPage');
const { useWorkspaceProjeto } = await import('../useWorkspaceProjeto');

const status = (campos: Partial<StatusExportCorte> = {}): StatusExportCorte => ({
  ...statusExportPendente({ corte_id: 'c1', numero: 1, titulo: 'Um corte' }),
  video_pronto: true,
  metadados_completos: true,
  ...campos,
});

let tela: Tela | undefined;
afterEach(async () => {
  await tela?.limpar();
  tela = undefined;
  Object.assign(h, { cortes: [], exportados: [], menus: [] });
  vi.clearAllMocks();
});

describe('faltaSoACapa', () => {
  it.each([
    ['só falta a capa', {}, true],
    ['com capa', { thumbnail_pronta: true }, false],
    ['falta o vídeo também', { video_pronto: false }, false],
    ['faltam os metadados também', { metadados_completos: false }, false],
    ['já está no YouTube', { youtube_url_publicado: 'https://youtu.be/x' }, false],
  ])('%s', (_nome, campos, esperado) => {
    expect(faltaSoACapa(status(campos))).toBe(esperado);
  });
});

describe('o "⋯" da linha', () => {
  const montar = (enviarSemCapa?: () => void) =>
    maisDaLinha({
      publicado: false, noYoutube: false, abrindoPasta: false, posProducao: vi.fn(), metadados: vi.fn(),
      abrirPasta: vi.fn(), informarUrl: vi.fn(), liberarPublicacao: vi.fn(), enviarSemCapa,
    }).find((i) => i.label === 'Enviar ao YouTube sem capa');

  it('oferece enviar sem capa, e o clique abre a conferência', () => {
    const abrir = vi.fn();
    montar(abrir)!.onClick!();
    expect(abrir).toHaveBeenCalledOnce();
    expect(montar()).toBeUndefined();
  });
});

describe('a conferência do envio', () => {
  const abrir = async (corte: StatusExportCorte, aoEnviar = vi.fn()) => {
    tela = await montarDialogo(
      <EnviarAoYoutubeDialog corte={corte} canal={undefined} capa={undefined} agendarEm="" setAgendarEm={vi.fn()} aoFechar={vi.fn()} aoEnviar={aoEnviar} />,
    );
    return aoEnviar;
  };

  it('sem capa, avisa, o botão diz que vai sem ela, e envia', async () => {
    const aoEnviar = await abrir(status());
    expect(tela!.texto()).toContain('Este corte está sem capa');
    await tela!.disparar(tela!.botao('Enviar ao YouTube agora, sem capa'), 'onClick');
    expect(aoEnviar).toHaveBeenCalledWith(expect.objectContaining({ corte_id: 'c1' }), '');
  });

  it('com capa, nada muda', async () => {
    await abrir(status({ thumbnail_pronta: true }));
    expect(tela!.texto()).not.toContain('sem capa');
    tela!.botao('Enviar ao YouTube agora');
  });
});

describe('o backend recusou por falta de capa', () => {
  let estado: ReturnType<typeof useWorkspaceProjeto>;
  const enviarERecusar = async (erro: Error) => {
    function Sonda() {
      estado = useWorkspaceProjeto();
      return null;
    }
    tela = await montarDialogo(
      <MemoryRouter initialEntries={['/projetos/p1']}>
        <Routes>
          <Route path="/projetos/:id" element={<Sonda />} />
        </Routes>
      </MemoryRouter>,
    );
    estado.enviarYoutube('c1', '2027-01-01T10:00:00.000Z');
    h.enviar.mock.calls[0][1].onError(erro);
    await assentar();
  };

  it('pergunta com o motivo, e "Publicar sem capa" reenvia com a mesma data', async () => {
    await enviarERecusar(new ErroDaApi(400, '{"detail":"Este corte não tem capa.","codigo":"sem_capa"}', ''));
    expect(h.enviar.mock.calls[0][0].body.sem_capa).toBe(false);
    expect(estado.confirmacao.pedido).toMatchObject({ descricao: 'Este corte não tem capa.', confirmLabel: 'Publicar sem capa' });
    expect(h.notify).not.toHaveBeenCalled();

    estado.confirmacao.confirmar();
    expect(h.enviar.mock.calls[1][0]).toEqual({ corteId: 'c1', body: { scheduled_at: '2027-01-01T10:00:00.000Z', sem_capa: true } });
  });

  it('outra falha segue como aviso, sem pergunta', async () => {
    await enviarERecusar(new ErroDaApi(500, '{"detail":"a cota acabou"}', ''));
    expect(estado.confirmacao.pedido).toBeNull();
    expect(h.notify).toHaveBeenCalledWith('a cota acabou', { tone: 'error' });
  });
});

describe('da linha do corte ao envio, na tela da live', () => {
  const ITEM = 'Enviar ao YouTube sem capa';
  const abrirTela = async (campos: Partial<StatusExportCorte> = {}) => {
    h.cortes = [{ id: 'c1', numero: 1, status: 'processado', inicio_seg: 0, fim_seg: 60, inicio_hms: '0', fim_hms: '1' }];
    h.exportados = [status(campos)];
    tela = await montarDialogo(
      <TooltipProvider>
        <MemoryRouter initialEntries={['/projetos/p1']}>
          <Routes>
            <Route path="/projetos/:id" element={<WorkspaceProjetoPage />} />
          </Routes>
        </MemoryRouter>
      </TooltipProvider>,
    );
    return h.menus.at(-1)!.find((i) => i.label === ITEM);
  };

  it('o item do "⋯" abre a conferência, e confirmar envia com a escolha', async () => {
    const item = await abrirTela();
    item!.onClick!();
    await assentar();
    expect(h.enviar).not.toHaveBeenCalled();
    await tela!.disparar(tela!.botao('Enviar ao YouTube agora, sem capa'), 'onClick');
    expect(h.enviar.mock.calls[0][0]).toEqual({ corteId: 'c1', body: { scheduled_at: null, sem_capa: true } });
  });

  it('com capa, a linha não oferece o envio sem capa', async () => {
    expect(await abrirTela({ thumbnail_pronta: true, pronto_publicar: true })).toBeUndefined();
  });
});
