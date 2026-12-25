import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { resumoDaPagina } from '@/features/temas/regrasDaPagina';
import type { PassagemComOrigem } from '@/features/editor/api/temas';
import { mensagemDaLimpeza } from '../limpezaDoProjeto';
import { useLimparArquivos } from '../useProjetos';

// RN-15: depois do Limpar, o operador sabe quanto do disco ficou com o que ele guardou.

const h = vi.hoisted(() => ({ limpar: vi.fn(), notify: vi.fn() }));
vi.mock('@/features/projetos/api', () => ({ projetosApi: { limparArquivosProjeto: h.limpar } }));
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: h.notify }) }));

const resposta = { message: '', liberado_mb: 4200, removidos: [] };
const guardou = { ...resposta, passagens_com_video: 3, passagens_sem_video: 0, passagens_mb: 120.5 };

afterEach(() => vi.clearAllMocks());

it('sem passagem guardada, diz só o que saiu', () => {
  expect(mensagemDaLimpeza(resposta)).toBe('4,2 GB liberados.');
  expect(mensagemDaLimpeza({ ...resposta, passagens_com_video: 0, passagens_sem_video: 0, passagens_mb: 0 })).toBe('4,2 GB liberados.');
});

it('diz quantas passagens ficaram com o vídeo e quanto elas ocupam', () => {
  expect(mensagemDaLimpeza(guardou)).toBe('4,2 GB liberados. 3 passagens guardadas ficaram com o vídeo e ocupam 120,5 MB.');
  expect(mensagemDaLimpeza({ ...guardou, passagens_com_video: 1 })).toContain('1 passagem guardada ficou com o vídeo e ocupa 120,5 MB.');
});

it('não esconde a passagem que ficou sem vídeo', () => {
  expect(mensagemDaLimpeza({ ...guardou, passagens_com_video: 0, passagens_sem_video: 1 })).toBe(
    '4,2 GB liberados. 1 passagem guardada ficou só com a fala: não havia mais vídeo da live para copiar.',
  );
});

it('a página dos temas mostra o total do disco só quando há vídeo guardado', () => {
  const passagens = [{ id: 'a', tema: 'Platão', tema_id: 't1' } as PassagemComOrigem];
  expect(resumoDaPagina(passagens, 1500)).toBe('1 passagem guardada em 1 tema · 1,5 GB de vídeo no disco');
  expect(resumoDaPagina(passagens, 0)).toBe('1 passagem guardada em 1 tema');
});

function Botao() {
  const limpar = useLimparArquivos();
  return <button type="button" onClick={() => limpar.mutate({ id: 'p1' })}>Limpar</button>;
}

async function limparNaTela() {
  const tela = montarComElementos(<QueryClientProvider client={new QueryClient()}><Botao /></QueryClientProvider>);
  await assentar();
  await tela.disparar(tela.botao('Limpar'), 'onClick');
  await assentar();
  await tela.limpar();
}

it('o aviso chega à tela', async () => {
  h.limpar.mockResolvedValue(guardou);
  await limparNaTela();
  expect(h.notify).toHaveBeenCalledWith(mensagemDaLimpeza(guardou), { tone: 'success' });
});

it('a limpeza cancelada chega com o motivo', async () => {
  h.limpar.mockRejectedValue(new Error('Nada foi apagado: não deu para guardar o vídeo.'));
  await limparNaTela();
  expect(h.notify).toHaveBeenCalledWith(expect.stringContaining('Nada foi apagado'), { tone: 'error' });
});
