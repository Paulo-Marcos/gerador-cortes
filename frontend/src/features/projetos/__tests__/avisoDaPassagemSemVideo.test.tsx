import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { useLimparArquivos } from '../useProjetos';

// RN-15: a passagem que ficou sem vídeo não volta, então o aviso que a conta espera ser lido.

const h = vi.hoisted(() => ({ limpar: vi.fn(), notify: vi.fn() }));
vi.mock('@/features/projetos/api', () => ({ projetosApi: { limparArquivosProjeto: h.limpar } }));
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: h.notify }) }));

function Botao() {
  const limpar = useLimparArquivos();
  return <button type="button" onClick={() => limpar.mutate({ id: 'p1' })}>Limpar</button>;
}

it.each([
  [1, { tone: 'success', duracaoMs: null }],
  [0, { tone: 'success' }],
])('com %i passagem sem vídeo, o aviso sai com %o', async (sem, opcoes) => {
  h.limpar.mockResolvedValue({
    message: '', liberado_mb: 4200, removidos: [], passagens_com_video: 2, passagens_sem_video: sem, passagens_mb: 80,
  });
  const tela = montarComElementos(<QueryClientProvider client={new QueryClient()}><Botao /></QueryClientProvider>);
  await assentar();
  await tela.disparar(tela.botao('Limpar'), 'onClick');
  await assentar();
  await tela.limpar();
  expect(h.notify).toHaveBeenLastCalledWith(expect.stringContaining('4,2 GB liberados.'), opcoes);
});
