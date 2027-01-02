import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { campo, clienteSemRede, montarDialogo, provarDescarte } from '@/components/ui/__tests__/provaDaGuarda';
import { FaixaDoResumo, SituacaoDoResumo } from '../FaixaDoResumo';
import { MontarResumoDialog } from '../MontarResumoDialog';
import { erroDaDuracao, relerEm, resumoApi, type ResumoDaLive } from '../resumoDaLive';
import { resumoDaLiveKey } from '../useResumoDaLive';

// RN-93: o botão "Montar resumo", o andamento, a falha com nova tentativa e o roteiro pronto.

// Nada de rede: um teste de tela nunca fala com um backend que esteja de pé.
vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));

const resumo = (campos: Partial<ResumoDaLive> = {}): ResumoDaLive => ({
  gerando: false,
  falha: '',
  impedimento: '',
  resumos: [],
  duracao_min: 8,
  duracao_max: 12,
  menor_duracao: 2,
  maior_duracao: 60,
  ...campos,
});
const PRONTO = { tema_id: 't1', tema: 'Resumo: A live', passagens: 7 };

const desenhar = (campos: Partial<ResumoDaLive>) =>
  renderToStaticMarkup(
    <MemoryRouter>
      <SituacaoDoResumo resumo={resumo(campos)} aoPedir={() => undefined} />
    </MemoryRouter>,
  );

describe('a faixa do resumo na tela da live', () => {
  it('sem resumo, convida a montar e diz que o vídeo só sai depois da revisão', () => {
    const html = desenhar({});
    expect(html).toContain('Montar resumo');
    expect(html).toContain('para você revisar antes de gerar o vídeo');
  });

  it('gerando, mostra o andamento, sem botão para pedir outro', () => {
    const html = desenhar({ gerando: true });
    expect(html).toContain('role="status"');
    expect(html).toContain('você pode sair desta tela');
    expect(html).not.toContain('<button');
  });

  it('a falha aparece com o motivo e a nova tentativa', () => {
    const html = desenhar({ falha: 'O roteiro da IA não serve.' });
    expect(html).toContain('role="alert"');
    expect(html).toContain('O roteiro da IA não serve.');
    expect(html).toContain('Tentar de novo');
  });

  it('o impedimento diz a saída e desliga o botão', () => {
    const html = desenhar({ impedimento: 'Use "Baixar de novo", no cartão dela na Biblioteca.' });
    expect(html).toContain('Baixar de novo');
    expect(html).toMatch(/<button[^>]*disabled/);
  });

  it('pronto, leva ao roteiro na montagem, e o botão monta outro', () => {
    const html = desenhar({ resumos: [PRONTO, { tema_id: 't0', tema: 'Antigo', passagens: 1 }] });
    expect(html).toContain('href="/temas/t1/montagem"');
    expect(html).toContain('· 7 passagens');
    expect(html).toContain('href="/temas/t0/montagem"');
    expect(html).toContain('· 1 passagem<');
    expect(html).toContain('Montar outro');
  });

  it('com a falha de um novo pedido, o resumo anterior continua à mão', () => {
    const html = desenhar({ resumos: [PRONTO], falha: 'Sem login.' });
    expect(html).toContain('href="/temas/t1/montagem"');
    expect(html).toContain('Sem login.');
  });

  it('enquanto não leu, não afirma nada', () => {
    const html = renderToStaticMarkup(
      <QueryClientProvider client={clienteSemRede()}>
        <FaixaDoResumo projetoId="p1" />
      </QueryClientProvider>,
    );
    expect(html).toBe('');
  });
});

describe('o que a tela relê e o que aceita', () => {
  it('relê enquanto gera e enquanto está impedido, e para quando acaba', () => {
    expect(relerEm(resumo({ gerando: true }))).toBe(3_000);
    expect(relerEm(resumo({ impedimento: 'Espere.' }))).toBe(15_000);
    expect(relerEm(resumo())).toBe(false);
    expect(relerEm(undefined)).toBe(false);
  });

  it.each([
    ['8', '12', ''],
    ['8.5', '12', 'Use minutos inteiros.'],
    ['', '12', 'Escolha de 2 a 60 minutos.'],
    ['8', '61', 'Escolha de 2 a 60 minutos.'],
    ['12', '8', 'O máximo precisa ser maior que o mínimo.'],
  ])('duração de %s a %s: %s', (min, max, erro) => {
    expect(erroDaDuracao(min, max, resumo())).toBe(erro);
  });
});

describe('o diálogo do pedido', () => {
  let limpar: (() => Promise<unknown>) | undefined;
  afterEach(async () => {
    await limpar?.();
    limpar = undefined;
    vi.restoreAllMocks();
  });

  const abrir = async (aoFechar: () => void, campos: Partial<ResumoDaLive> = {}) => {
    const tela = await montarDialogo(<MontarResumoDialog projetoId="p1" resumo={resumo(campos)} aoFechar={aoFechar} />);
    limpar = () => tela.limpar();
    return tela;
  };
  const enviar = async (tela: Awaited<ReturnType<typeof abrir>>) => {
    await tela.disparar(tela.achar((n) => n.nodeName === 'FORM')[0], 'onSubmit', { preventDefault: () => undefined });
    await assentar();
  };

  it('pede com a duração digitada e fecha', async () => {
    const montar = vi.spyOn(resumoApi, 'montar').mockResolvedValue({ message: 'ok' } as never);
    const fechou = vi.fn();
    const tela = await abrir(fechou);
    expect(tela.texto()).toContain('Nenhum vídeo é gerado agora');
    expect(tela.texto()).not.toContain('resumo novo');
    await tela.digitar(campo(tela, 'duracao_max'), '15');
    await enviar(tela);
    expect(montar).toHaveBeenCalledWith('p1', { duracao_min: 8, duracao_max: 15 });
    expect(fechou).toHaveBeenCalledTimes(1);
  });

  it('com resumo pronto, avisa que será outro e que o atual fica', async () => {
    const tela = await abrir(vi.fn(), { resumos: [PRONTO] });
    expect(tela.texto()).toContain('Os que já existem ficam como estão.');
  });

  it('a duração errada não é enviada', async () => {
    const montar = vi.spyOn(resumoApi, 'montar');
    const tela = await abrir(vi.fn());
    await tela.digitar(campo(tela, 'duracao_min'), '20');
    await enviar(tela);
    expect(montar).not.toHaveBeenCalled();
    expect(tela.texto()).toContain('O máximo precisa ser maior que o mínimo.');
  });

  it('recusado pelo backend, fica aberto com o motivo', async () => {
    vi.spyOn(resumoApi, 'montar').mockRejectedValue(new Error('Sobram só 5 min de fala nesta live.'));
    const fechou = vi.fn();
    const tela = await abrir(fechou);
    await enviar(tela);
    expect(tela.texto()).toContain('Sobram só 5 min');
    expect(fechou).not.toHaveBeenCalled();
  });
});

describe('a faixa com o dado lido', () => {
  it('o botão abre o diálogo', async () => {
    const tela = await montarDialogo(
      <MemoryRouter>
        <FaixaDoResumo projetoId="p1" />
      </MemoryRouter>,
      clienteSemRede((qc) => qc.setQueryData(resumoDaLiveKey('p1'), resumo())),
    );
    await tela.disparar(tela.achar((n) => n.nodeName === 'BUTTON')[0], 'onClick');
    expect(tela.texto()).toContain('Montar resumo da live');
    await tela.limpar();
  });
});

provarDescarte('montar o resumo da live', {
  dialogo: (fechar) => <MontarResumoDialog projetoId="p1" resumo={resumo()} aoFechar={fechar} />,
  mexer: (t) => t.digitar(campo(t, 'duracao_max'), '20'),
  valor: (t) => campo(t, 'duracao_max').props.value,
  mexido: '20',
});
