import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ErroDaApi } from '@/shared/api/problem';

// D-1283: quando a legenda da live não tem fala, o backend recusa os trechos com
// o motivo (400). O toast mostra o motivo, não "400 Bad Request — {"detail":...}".
// Sem DOM: o `useMutation` falso guarda as opções e o teste chama o `onError`.

type ComOnError = { onError: (erro: unknown) => void };

const h = vi.hoisted(() => ({ notify: vi.fn(), opcoes: [] as ComOnError[] }));

vi.mock('react', async (original) => ({
  ...(await original<typeof import('react')>()),
  useState: (inicial: unknown) => [inicial, () => {}],
  useRef: (inicial: unknown) => ({ current: inicial }),
  useEffect: () => {},
}));
vi.mock('@tanstack/react-query', () => ({
  useMutation: (opcoes: ComOnError) => {
    h.opcoes.push(opcoes);
    return { ...opcoes, mutate: vi.fn(), isPending: false };
  },
  useMutationState: () => [],
  useQuery: () => ({}),
  useQueryClient: () => ({}),
}));
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: h.notify }) }));

const { useGerarTrechosClaude } = await import('../useGeracoesDaIa');
const { useAnalisarDesviosTodos } = await import('@/features/projeto-detalhe/useProjetoDetalhe');

const MOTIVO =
  'Não pedi os trechos à IA. A legenda automática do YouTube veio sem fala: 35 caracteres por minuto.';
const recusa = () => new ErroDaApi(400, JSON.stringify({ detail: MOTIVO }), 'Bad Request');
const ultimaMutacao = () => h.opcoes[h.opcoes.length - 1];

beforeEach(() => {
  h.notify.mockClear();
  h.opcoes = [];
});

describe('aviso de legenda sem fala nos trechos', () => {
  it('o toast do Gerar trechos mostra só o motivo', () => {
    useGerarTrechosClaude('c1');
    ultimaMutacao().onError(recusa());

    expect(h.notify).toHaveBeenCalledWith(MOTIVO, { tone: 'error' });
  });

  it('o toast do Gerar trechos de todos mostra só o motivo', () => {
    useAnalisarDesviosTodos('p1');
    ultimaMutacao().onError(recusa());

    expect(h.notify).toHaveBeenCalledWith(MOTIVO, { tone: 'error' });
  });
});
