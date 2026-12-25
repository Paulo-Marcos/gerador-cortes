import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, expect, it, vi } from 'vitest';
import { montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';

// RN-51: o vídeo subiu e a capa não. O operador precisa ver que falta algo, sem que pareça erro.

const h = vi.hoisted(() => ({ enviar: vi.fn(), notify: vi.fn() }));
vi.mock('@/components/ui/toaster', async (original) => ({
  ...(await original<typeof import('@/components/ui/toaster')>()),
  useToast: () => ({ notify: h.notify }),
}));
vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: () => undefined,
}));
const mutacao = () => ({ mutate: vi.fn(), isPending: false });
vi.mock('@/features/projeto-detalhe/useProjetoDetalhe', () => ({
  useProjeto: () => ({ data: { id: 'p1', status: 'analisado', titulo_live: 'Live', duracao_segundos: 60 }, refetch: vi.fn() }),
  useExportStatus: () => ({ data: { cortes: [] }, refetch: vi.fn() }),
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
  useCortesProjeto: () => ({ data: [{ id: 'c1', numero: 7 }], isError: false, error: null, refetch: vi.fn() }),
  useReordenarCortes: mutacao,
}));
vi.mock('@/features/diarizacao/useDiarizacao', () => ({ useAnaliseClaudeEmAndamento: () => false }));
vi.mock('@/hooks/useWarmupWaveforms', () => ({ useWarmupWaveforms: () => undefined }));
vi.mock('@/features/channels/useChannels', () => ({ useCanais: () => ({ data: { canais: [] } }) }));
vi.mock('../useHorarioSugerido', () => ({ useHorarioSugerido: () => ['', () => undefined] }));

const { useWorkspaceProjeto } = await import('../useWorkspaceProjeto');

let tela: Tela | undefined;
afterEach(async () => {
  await tela?.limpar();
  vi.clearAllMocks();
});

type Respostas = { onSuccess: (dados: object) => void; onError: (erro: Error) => void };
const RECADO = 'O corte subiu, mas a capa não entrou (sem permissão). Troque no YouTube Studio.';

it.each([
  [
    'a capa que não entrou é aviso que espera ser lido, com o motivo e o número do corte',
    (r: Respostas) => r.onSuccess({ status: 'ok', mensagem: RECADO }),
    [RECADO, { title: 'Corte #7.', tone: 'warning', duracaoMs: null }],
  ],
  [
    'sem ressalva, é sucesso',
    (r: Respostas) => r.onSuccess({ status: 'ok' }),
    ['Upload enviado para o YouTube.', { tone: 'success' }],
  ],
  [
    'o envio que falhou diz de qual corte é',
    (r: Respostas) => r.onError(new Error('Cota esgotada')),
    ['Cota esgotada', { title: 'Corte #7.', tone: 'error' }],
  ],
])('%s', async (_nome, responder, esperado) => {
  let estado!: ReturnType<typeof useWorkspaceProjeto>;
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
  estado.enviarYoutube('c1');
  responder(h.enviar.mock.calls[0][1]);
  expect(h.notify).toHaveBeenCalledWith(...esperado);
});
