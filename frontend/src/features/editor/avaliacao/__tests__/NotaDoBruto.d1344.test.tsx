import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { clicar, montarComFoco, type No } from '../../__tests__/domComFoco';
import { assentar } from '../../__tests__/domMinimo';
import type { AvaliacaoBruto } from '../api/avaliacaoBruto';
import { NotaDoBruto } from '../NotaDoBruto';
import { avaliacaoBrutoKey, esperarNotaNova } from '../useAvaliacaoBruto';

// D-1344: a nota do bruto à vista; o clique mostra os motivos, e o motivo leva ao ponto.
// O modal do Radix precisa de um navegador; aqui vale o que a tela põe dentro dele.
vi.mock('@/components/ui/modal', () => ({
  Modal: (p: { open: boolean; children: ReactNode; footer?: ReactNode }) =>
    p.open ? (
      <section>
        {p.children}
        {p.footer}
      </section>
    ) : null,
}));
vi.mock('@/components/ui/acao-de-ia', () => ({ AcaoDeIa: () => null }));

const motivo = (rotulo: string, live_seg: number | null) => ({
  tipo: 'emenda_abrupta',
  rotulo,
  gravidade: 'media' as const,
  momento: '07:18',
  descricao: 'A frase começa no meio.',
  live_seg,
});
const AVALIACAO = {
  id: 'av-1',
  corte_id: 'c1',
  projeto_id: 'p1',
  nota: 4,
  veredito: 'coesa',
  parecer: 'Começo, meio e fim.',
  apontamentos: [motivo('Emenda abrupta', 7310.3), motivo('Sem lugar na live', null)],
  duracao_seg: 549,
  duracao_hms: '00:09:09',
  total_emendas: 106,
  removido_seg: 409,
  modelo: 'sonnet',
  criado_em: '2026-12-26T21:29:57',
} as AvaliacaoBruto;

let tela: ReturnType<typeof montarComFoco> | null = null;
let onde = '';
afterEach(async () => {
  await tela?.limpar();
  tela = null;
});

function Onde() {
  const { pathname, search } = useLocation();
  onde = pathname + search;
  return null;
}

async function abrir(
  avaliacao: AvaliacaoBruto | null | undefined,
  p: { brutoPronto?: boolean; onIrAoPonto?: (seg: number) => void; esperando?: boolean } = {},
) {
  const qc = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false, gcTime: Infinity } } });
  if (avaliacao !== undefined) qc.setQueryData(avaliacaoBrutoKey('c1'), avaliacao);
  else qc.setQueryDefaults(avaliacaoBrutoKey('c1'), { queryFn: () => new Promise(() => undefined) });
  if (p.esperando) esperarNotaNova(qc, 'c1');
  tela = montarComFoco(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={['/pos']}>
        <Onde />
        <NotaDoBruto projetoId="p1" corteId="c1" brutoPronto={p.brutoPronto ?? true} onIrAoPonto={p.onIrAoPonto} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await assentar();
}

const texto = () => tela!.documento.body.textContent;
const botao = (trecho: string) =>
  tela!.documento.body.achar((n) => n.nodeName === 'BUTTON' && n.textContent.includes(trecho));
const estrelas = () => tela!.documento.body.achar((n) => n.getAttribute('aria-label') === 'Nota 4 de 5');
const clicarE = async (no: No | null) => {
  clicar(no!);
  await assentar();
};
const abrirMotivos = () => clicarE(tela!.documento.body.achar((n) => n.nodeName === 'BUTTON'));

describe('D-1344 · a nota à vista', () => {
  it('mostra as estrelas, e os motivos só depois do clique', async () => {
    await abrir(AVALIACAO);
    expect(estrelas()).not.toBeNull();
    expect(texto()).not.toContain('Emenda abrupta');
    await abrirMotivos();
    expect(texto()).toContain('Emenda abrupta');
    expect(texto()).toContain('Começo, meio e fim.');
  });

  it('bruto pronto sem nota diz "Sem nota"; sem bruto e sem nota, não aparece nada', async () => {
    await abrir(null);
    expect(texto()).toBe('Sem nota');
    await tela!.limpar();
    await abrir(null, { brutoPronto: false });
    expect(texto()).toBe('');
  });

  it('enquanto a nota carrega, não afirma que o corte está sem nota', async () => {
    await abrir(undefined);
    expect(texto()).toBe('');
  });

  it('bruto novo com a nota a caminho diz "Avaliando…", e não a nota do bruto anterior', async () => {
    await abrir({ ...AVALIACAO, do_bruto_atual: false }, { esperando: true });
    expect(texto()).toBe('Avaliando…');
    expect(estrelas()).toBeNull();
  });
});

describe('D-1344 · a nota que ficou para trás', () => {
  it('sem espera em curso (página recarregada, avaliação que falhou), diz que é do bruto anterior', async () => {
    await abrir({ ...AVALIACAO, do_bruto_atual: false });
    expect(estrelas()).not.toBeNull();
    expect(texto()).toContain('do bruto anterior');
  });

  it('a nota do bruto em disco não leva esse aviso', async () => {
    await abrir({ ...AVALIACAO, do_bruto_atual: true });
    expect(texto()).not.toContain('do bruto anterior');
  });
});

describe('D-1344 · do motivo ao ponto', () => {
  it('no Bruto, leva o player ao ponto e fecha o modal', async () => {
    const ir = vi.fn();
    await abrir(AVALIACAO, { onIrAoPonto: ir });
    await abrirMotivos();
    await clicarE(botao('Emenda abrupta'));
    expect(ir.mock.calls).toEqual([[7310.3]]);
    expect(texto()).not.toContain('Emenda abrupta');
    expect(onde).toBe('/pos');
  });

  it('na Pós, abre a tela de corte nesse ponto', async () => {
    await abrir(AVALIACAO);
    await abrirMotivos();
    await clicarE(botao('Emenda abrupta'));
    const [caminho, busca] = onde.split('?');
    expect(caminho).toBe('/projetos/p1/cortes/c1');
    expect(Number(new URLSearchParams(busca).get('ponto'))).toBe(7310.3);
  });

  it('na Pós há também a ida à tela de corte sem escolher um motivo; no Bruto já se está nela', async () => {
    await abrir(AVALIACAO, { onIrAoPonto: vi.fn() });
    await abrirMotivos();
    expect(botao('Abrir a tela de corte')).toBeNull();
    await tela!.limpar();
    await abrir(AVALIACAO);
    await abrirMotivos();
    await clicarE(botao('Abrir a tela de corte'));
    expect(onde).toBe('/projetos/p1/cortes/c1?fase=1');
  });

  it('o motivo sem lugar na live aparece, mas não promete um clique', async () => {
    await abrir(AVALIACAO);
    await abrirMotivos();
    expect(texto()).toContain('Sem lugar na live');
    expect(botao('Sem lugar na live')).toBeNull();
    expect(texto()).not.toContain('não têm um ponto na live');
  });

  it('se nenhum motivo tem ponto (nota antiga), diz por que e o que fazer', async () => {
    await abrir({ ...AVALIACAO, apontamentos: [motivo('Emenda abrupta', null)] });
    await abrirMotivos();
    expect(texto()).toContain('não têm um ponto na live para abrir. Se a nota for antiga, reavaliar');
  });
});
