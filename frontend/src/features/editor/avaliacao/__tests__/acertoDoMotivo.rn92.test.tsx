import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MotivoEmAvaliacao } from '@/features/post-production/MotivoEmAvaliacao';
import { clicar, montarComFoco, type No } from '../../__tests__/domComFoco';
import { assentar } from '../../__tests__/domMinimo';
import { AvaliacaoBrutoPanel } from '../AvaliacaoBrutoPanel';
import { avaliacaoBrutoApi, type ApontamentoBruto, type AvaliacaoBruto } from '../api/avaliacaoBruto';
import { avaliacaoBrutoKey } from '../useAvaliacaoBruto';

// RN-92: a marca do operador no cartão e na faixa da Pós, e o que o app deduziu dito à parte.
vi.mock('@/components/ui/acao-de-ia', () => ({ AcaoDeIa: () => null }));

const motivo = (muda: Partial<ApontamentoBruto> = {}): ApontamentoBruto => ({
  tipo: 't', rotulo: 'Emenda abrupta', gravidade: 'media', momento: '01:00', descricao: '', live_seg: 700, momento_no_bruto_seg: 60, ...muda,
});
type DaRede = NonNullable<Awaited<ReturnType<typeof avaliacaoBrutoApi.julgar>>>;
const nota = (itens: ApontamentoBruto[], muda: Partial<AvaliacaoBruto> = {}) =>
  ({ id: 'av-1', corte_id: 'c1', projeto_id: 'p1', nota: 3, veredito: 'coesa', parecer: '', aberta: true, video_na_pos: 'raw', removido_seg: 0, apontamentos: itens, ...muda }) as DaRede;

let tela: ReturnType<typeof montarComFoco> | null = null;
const julgar = vi.spyOn(avaliacaoBrutoApi, 'julgar');
const registrarAbertura = vi.spyOn(avaliacaoBrutoApi, 'registrarAbertura');
beforeEach(() => {
  julgar.mockReset();
  registrarAbertura.mockReset();
});
afterEach(async () => {
  await tela?.limpar();
  tela = null;
});

async function montar(avaliacao: AvaliacaoBruto, no: ReactNode, endereco = '/') {
  const qc = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false, gcTime: Infinity } } });
  qc.setQueryData(avaliacaoBrutoKey('c1'), avaliacao);
  tela = montarComFoco(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[endereco]}>{no}</MemoryRouter>
    </QueryClientProvider>,
  );
  await assentar();
}
const noPainel = (avaliacao: AvaliacaoBruto) => montar(avaliacao, <AvaliacaoBrutoPanel corteId="c1" />);
const naPos = (avaliacao: AvaliacaoBruto) =>
  montar(
    avaliacao,
    <MotivoEmAvaliacao projetoId="p1" corteId="c1" pronto onTocar={vi.fn()} onPausar={vi.fn()} onFechar={vi.fn()} />,
    '/projetos/p1/post-production?corte=c1&nota=av-1&motivo=1',
  );
const texto = () => tela!.documento.body.textContent;
const botao = (rotulo: string) =>
  tela!.documento.body.achar((n) => n.nodeName === 'BUTTON' && n.textContent === rotulo) as No;
const marcado = (rotulo: string) => botao(rotulo).getAttribute('aria-pressed');
const clicarEm = async (rotulo: string) => {
  clicar(botao(rotulo));
  await assentar();
};

describe('RN-92 · a marca do operador', () => {
  it('um clique marca, e o segundo no mesmo botão desfaz', async () => {
    const marcadaComo = nota([motivo({ julgamento: 'acertou', julgado_por: 'operador' })]);
    julgar.mockResolvedValueOnce(marcadaComo);
    await noPainel(nota([motivo()]));
    expect([marcado('Acertou'), marcado('Não acertou')]).toEqual(['false', 'false']);
    await clicarEm('Acertou');
    expect(julgar).toHaveBeenLastCalledWith('av-1', 0, 'acertou');
    expect(marcado('Acertou')).toBe('true');
    julgar.mockResolvedValueOnce(nota([motivo()]));
    await clicarEm('Acertou');
    expect(julgar).toHaveBeenLastCalledWith('av-1', 0, null);
    expect(marcado('Acertou')).toBe('false');
  });

  it('na faixa da Pós, marca o motivo que está aberto', async () => {
    julgar.mockResolvedValueOnce(nota([motivo(), motivo({ julgamento: 'nao_acertou', julgado_por: 'operador' })]));
    await naPos(nota([motivo(), motivo()]));
    await clicarEm('Não acertou');
    expect(julgar).toHaveBeenLastCalledWith('av-1', 1, 'nao_acertou');
    expect(marcado('Não acertou')).toBe('true');
  });

  it('se a marca não se guarda, diz, e não a mostra como feita', async () => {
    julgar.mockRejectedValueOnce(new Error('caiu'));
    await noPainel(nota([motivo()]));
    await clicarEm('Acertou');
    expect(tela!.documento.body.achar((n) => n.getAttribute('role') === 'alert')).not.toBeNull();
    expect(marcado('Acertou')).toBe('false');
  });
});

describe('RN-92 · o que o app deduziu', () => {
  it.each([
    ['nao_acertou', 'conta como “Não acertou”: o corte foi aprovado sem mudança neste ponto'],
    ['acertou', 'conta como “Acertou”: você mexeu neste ponto depois da nota'],
  ] as const)('%s vem por escrito, e não acende botão', async (julgamento, frase) => {
    await noPainel(nota([motivo({ julgamento, julgado_por: 'app' })]));
    expect(texto()).toContain(frase);
    expect([marcado('Acertou'), marcado('Não acertou')]).toEqual(['false', 'false']);
  });

  it('sem resposta, não afirma nada', async () => {
    await noPainel(nota([motivo()]));
    expect(texto()).not.toContain('Sem a sua marca');
  });
});

describe('RN-92 · a abertura dos motivos', () => {
  it.each([['no cartão', noPainel], ['na faixa da Pós', naPos]] as const)('%s, registra uma vez', async (_, abrir) => {
    registrarAbertura.mockResolvedValue(nota([motivo(), motivo()]));
    await abrir(nota([motivo(), motivo()], { aberta: false }));
    expect(registrarAbertura.mock.calls.map(([id]) => id)).toEqual(['av-1']);
  });

  it('nota já aberta não se registra de novo', async () => {
    await noPainel(nota([motivo()]));
    expect(registrarAbertura).not.toHaveBeenCalled();
  });
});
