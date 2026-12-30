import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { isValidElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Button } from '@/components/ui/button';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { dosTipo, textoDe } from '@/features/editor/__tests__/telaSemDom';
import type { DestinoEscalonado, Escalonamento } from '../api/escalonamento';
import type { SugestaoDoDestino } from '../api/sugestoes';

/** RN-86: a sugestão chega ao formulário da rede certa, e só o Salvar grava. */
const h = vi.hoisted(() => ({
  ver: vi.fn(),
  sugestoes: vi.fn(),
  salvar: vi.fn(),
  publico: vi.fn(),
  fila: vi.fn(),
  resetar: vi.fn(),
}));

vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: vi.fn() }) }));
vi.mock('../api/sugestoes', () => ({ sugestoesApi: { ver: h.sugestoes } }));
vi.mock('../api/escalonamento', () => ({
  escalonamentoApi: {
    ver: h.ver,
    salvarDestino: h.salvar,
    salvarPublico: h.publico,
    salvarFila: h.fila,
    resetar: h.resetar,
  },
}));

const { BlocosDoDestinoForm } = await import('../BlocosDoDestinoForm');
const { EscalonamentoSection } = await import('../EscalonamentoSection');
const { HorariosComSugestoes } = await import('../HorariosComSugestoes');
const { SugestaoDeHorarios } = await import('../SugestaoDeHorarios');
const hooks = await import('../useEscalonamento');
const { useSalvarFila } = await import('../useSalvarFila');
const { ESCALONAMENTO_KEY, SUGESTOES_KEY } = hooks;

const TODOS = [0, 1, 2, 3, 4, 5, 6];
const DIAS = ['segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo'];
const HOJE = {
  blocos: ['12:00', '18:00'],
  itens_por_bloco: 4,
  teto_por_dia: 8,
  intervalo_minimo_min: 15,
  dias_ativos: TODOS,
};
const SUGERIDO = { ...HOJE, blocos: ['12:00', '13:30'], itens_por_bloco: 1, teto_por_dia: 2, intervalo_minimo_min: 90 };
const rede = (destino: string, rotulo: string): DestinoEscalonado => ({
  destino,
  rotulo,
  parametros: HOJE,
  padrao: HOJE,
  personalizado: false,
});
const DADOS: Escalonamento = {
  faixas: [],
  faixas_padrao: [],
  publico_personalizado: false,
  dias_da_semana: DIAS,
  destinos: [rede('youtube', 'YouTube'), rede('tiktok', 'TikTok')],
};
const SUGESTAO: SugestaoDoDestino = {
  destino: 'youtube',
  parametros: SUGERIDO,
  origem: 'grade_padrao',
  grade_aproximada: false,
  canal: null,
  estudo: { fonte: 'F', url: 'https://exemplo.com', lido_em: '2026-12-27', resumo: 'R.', frequencia: 'Q.' },
  maximo_hoje: 12,
  maximo_sugerido: 8,
};

const cliente = () =>
  new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });

const desenhar = (no: ReactNode, c = cliente()) => {
  c.setQueryData(ESCALONAMENTO_KEY, DADOS);
  return renderToStaticMarkup(<QueryClientProvider client={c}>{no}</QueryClientProvider>);
};

/** Roda um componente com os efeitos de verdade e devolve a árvore que ele escreveu. */
async function rodar(tela: () => ReactNode, c = cliente()) {
  let arvore: ReactNode = null;
  function Sonda() {
    arvore = tela();
    return null;
  }
  const { limpar } = montar(
    <QueryClientProvider client={c}>
      <Sonda />
    </QueryClientProvider>,
  );
  await assentar();
  return { arvore: () => arvore, limpar };
}

beforeEach(() => vi.clearAllMocks());

describe('a sugestão na seção de horários', () => {
  it('aparece só no formulário da rede dela', () => {
    const html = desenhar(<EscalonamentoSection sugestoes={[SUGESTAO]} />);
    expect(html).toContain('aria-label="Horários sugeridos para YouTube"');
    expect(html).not.toContain('Horários sugeridos para TikTok');
  });

  it('sem sugestão, os horários continuam editáveis', () => {
    const html = desenhar(<EscalonamentoSection />);
    expect(html).toContain('Salvar YouTube');
    expect(html).not.toContain('Horários sugeridos');
  });

  it('a busca entrega as sugestões à seção; se falhar, avisa e mantém a seção', async () => {
    h.sugestoes.mockResolvedValueOnce({ destinos: [SUGESTAO] });
    const certa = await rodar(() => HorariosComSugestoes());
    expect(dosTipo(certa.arvore(), EscalonamentoSection)[0].props.sugestoes).toEqual([SUGESTAO]);
    expect(dosTipo(certa.arvore(), EstadoDeErro)).toHaveLength(0);
    await certa.limpar();

    h.sugestoes.mockRejectedValueOnce(new Error('fora do ar'));
    const falha = await rodar(() => HorariosComSugestoes());
    expect(dosTipo(falha.arvore(), EstadoDeErro)).toHaveLength(1);
    expect(dosTipo(falha.arvore(), EscalonamentoSection)).toHaveLength(1);
    await falha.limpar();
  });
});

describe('o canal foi trocado sem reiniciar', () => {
  it('a sugestão guardada do canal anterior sai da tela', async () => {
    h.sugestoes.mockRejectedValueOnce(new Error('O canal foi trocado.'));
    const c = cliente();
    c.setQueryData(SUGESTOES_KEY, { destinos: [SUGESTAO] });
    void c.invalidateQueries({ queryKey: SUGESTOES_KEY });
    const tela = await rodar(() => HorariosComSugestoes(), c);
    expect(dosTipo(tela.arvore(), EstadoDeErro)).toHaveLength(1);
    expect(dosTipo(tela.arvore(), EscalonamentoSection)[0].props.sugestoes).toBeUndefined();
    await tela.limpar();
  });
});

describe('usar os horários sugeridos', () => {
  it('preenche o formulário inteiro sem gravar, e o Salvar manda o que foi preenchido', async () => {
    const onSave = vi.fn();
    const tela = await rodar(() =>
      BlocosDoDestinoForm({
        destino: DADOS.destinos[0],
        sugestao: SUGESTAO,
        diasDaSemana: DIAS,
        pending: false,
        onSave,
        onReset: vi.fn(),
        onSugerir: vi.fn(),
      }),
    );
    const cartao = () => dosTipo(tela.arvore(), SugestaoDeHorarios)[0].props;
    (cartao().onUsar as (p: unknown) => void)(SUGERIDO);
    await assentar();
    expect(cartao().noFormulario).toEqual(SUGERIDO);
    expect(cartao().atual).toEqual(HOJE);
    expect(onSave).not.toHaveBeenCalled();

    const formulario = tela.arvore();
    if (!isValidElement<{ onSubmit: (e: unknown) => void }>(formulario)) throw new Error('sem form');
    formulario.props.onSubmit({ preventDefault() {} });
    expect(onSave).toHaveBeenCalledWith(SUGERIDO);
    await tela.limpar();
  });

  it('o botão do cartão entrega os horários sugeridos', () => {
    const onUsar = vi.fn();
    const cartao = SugestaoDeHorarios({
      rotulo: 'YouTube',
      atual: HOJE,
      noFormulario: HOJE,
      sugestao: SUGESTAO,
      diasDaSemana: DIAS,
      onUsar,
    });
    const botao = dosTipo(cartao, Button).find((b) => textoDe(b) === 'Usar estes horários');
    (botao?.props.onClick as () => void)();
    expect(onUsar).toHaveBeenCalledWith(SUGERIDO);
  });
});

describe('a grade do público', () => {
  const salvarDesligado = (html: string) =>
    /<button[^>]*disabled=""[^>]*>Salvar referência/.test(html);

  it('ainda não gravada, dá para gravar o padrão como está; já gravada, só o que mudou', () => {
    expect(salvarDesligado(desenhar(<EscalonamentoSection />))).toBe(false);
    const c = cliente();
    c.setQueryData(ESCALONAMENTO_KEY, { ...DADOS, publico_personalizado: true });
    const html = renderToStaticMarkup(
      <QueryClientProvider client={c}>
        <EscalonamentoSection />
      </QueryClientProvider>,
    );
    expect(salvarDesligado(html)).toBe(true);
  });

});

describe('as sugestões se refazem depois de gravar', () => {
  // Salvar uma fila do TikTok muda a sugestão da outra; a grade e a fila mudam as contas.
  it.each([
    ['a grade', h.publico, hooks.useSalvarPublico, []],
    ['uma rede', h.salvar, hooks.useSalvarDestino, { destino: 'tiktok', parametros: HOJE }],
    ['a volta ao padrão', h.resetar, hooks.useResetarEscalonamento, 'tiktok'],
    ['o controle da fila', h.fila, useSalvarFila, { destino: 'tiktok', fila: {} }],
  ])('%s', async (_nome, chamada, usar, pedido) => {
    chamada.mockResolvedValueOnce(DADOS);
    const c = cliente();
    c.setQueryData(SUGESTOES_KEY, { destinos: [SUGESTAO] });
    let gravar: ((p: never) => Promise<unknown>) | null = null;
    const tela = await rodar(() => {
      gravar = (usar as () => { mutateAsync: (p: never) => Promise<unknown> })().mutateAsync;
      return null;
    }, c);
    await gravar!(pedido as never);
    expect(c.getQueryState(SUGESTOES_KEY)?.isInvalidated).toBe(true);
    await tela.limpar();
  });
});
