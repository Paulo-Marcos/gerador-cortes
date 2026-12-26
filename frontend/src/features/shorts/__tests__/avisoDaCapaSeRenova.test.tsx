import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { PassoDesenharCapa } from '../PassoDesenharCapa';
import { GerarCapaComIA } from '../AcoesRapidasDoShort';
import { shortsApi } from '../shortsApi';
import { shortsDoCorteKey, useGerarCapa, useSubirArteDaCapa } from '../useShortsDoCorte';
import { PRONTOS_KEY } from '../useShortsProntos';

// RN-73: o aviso da capa vem na lista do corte e na dos prontos. Trocada a capa, por
// qualquer caminho, as duas são relidas; senão o aviso fica na tela depois de resolvido.

let artePronta: (() => void) | undefined;
vi.mock('@/features/capa-chatgpt/GerarNoChatGPT', () => ({
  AndamentoDoPedido: () => null,
  GerarNoChatGPT: (p: { aoConcluir: () => void }) => {
    artePronta = p.aoConcluir;
    return null;
  },
}));
vi.mock('@/features/capa-chatgpt/useCapaNoChatGPT', () => ({
  pedidoEmVoo: () => false,
  useConfiguracaoCapaChatgpt: () => ({ data: undefined }),
  usePedidoDaCapa: (_d: string, _id: string, _t: string, aoConcluir: () => void) => {
    artePronta = aoConcluir;
    return { data: undefined };
  },
}));

const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });

beforeEach(() => {
  vi.spyOn(shortsApi, 'gerarCapa').mockResolvedValue({} as never);
  vi.spyOn(shortsApi, 'subirArteDaCapa').mockResolvedValue({} as never);
  vi.spyOn(shortsApi, 'obterPromptDaCapa').mockResolvedValue({ prompt: '' } as never);
  qc.setQueryData(shortsDoCorteKey('c1'), { shorts: [] });
  qc.setQueryData(PRONTOS_KEY, { shorts: [] });
});
afterEach(() => {
  qc.clear();
  vi.restoreAllMocks();
});

let trocar: () => Promise<unknown>;
function PeloQuadro() {
  const gerar = useGerarCapa('s1');
  trocar = () => gerar.mutateAsync({ instante_seg: 3 });
  return null;
}
function PelaArteEnviada() {
  const subir = useSubirArteDaCapa('s1');
  trocar = () => subir.mutateAsync(new File([], 'arte.png'));
  return null;
}

describe('o aviso da capa some quando a capa é trocada', () => {
  it.each([
    ['outro quadro', <PeloQuadro key="q" />, () => trocar()],
    ['a arte enviada', <PelaArteEnviada key="a" />, () => trocar()],
    ['a arte do robô, no modal', <PassoDesenharCapa key="m" shortId="s1" prompt="x" ocupado={false} />, async () => artePronta?.()],
    ['a arte do robô, na lista', <GerarCapaComIA key="l" shortId="s1" />, async () => artePronta?.()],
  ])('por %s', async (_nome, no, acao) => {
    renderToStaticMarkup(<QueryClientProvider client={qc}>{no}</QueryClientProvider>);
    expect(qc.getQueryState(PRONTOS_KEY)?.isInvalidated).toBe(false);
    await acao();
    expect(qc.getQueryState(shortsDoCorteKey('c1'))?.isInvalidated).toBe(true);
    expect(qc.getQueryState(PRONTOS_KEY)?.isInvalidated).toBe(true);
  });
});
