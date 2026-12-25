import { MutationObserver, QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { EtapaDaCadeia, SituacaoDaCadeia } from '../api';

// RN-61: a tela mostra em que passo a análise automática está, aberta a qualquer momento,
// só com o que o backend responde: nada aqui disparou a análise.

vi.hoisted(() => vi.stubEnv('VITE_API_URL', 'http://api.test/api'));
const repetir = vi.hoisted(() => vi.fn());
const pedir = vi.hoisted(() => vi.fn());
vi.mock('../api', () => ({ cadeiaApi: { situacao: vi.fn(), pedir, repetir } }));

const { ToastProvider } = await import('@/components/ui/toaster');
const { PainelDaCadeia } = await import('../PainelDaCadeia');
const { mutacaoDePedir, mutacaoDeRepetir, relerALive } = await import('../useCadeiaDaAnalise');
const { cadeiaKey } = await import('@/shared/chavesDeCache');
const { opcoesDaAnaliseComAsDuas } = await import('@/features/diarizacao/useDiarizacao');
const { cadeiaPodeAndar, marcoDaCadeia } = await import('../leituraDaCadeia');
const { BotaoAnalisarLive } = await import('@/features/projeto-detalhe/BotaoAnalisarLive');
const { useAcaoDeAnalisar } = await import('@/features/projeto-detalhe/useAcaoDeAnalisar');

type Situacoes = [EtapaDaCadeia['situacao'], EtapaDaCadeia['situacao'], EtapaDaCadeia['situacao']];

function cadeia(situacoes: Situacoes, resto: Partial<SituacaoDaCadeia> = {}): SituacaoDaCadeia {
  const nomes = ['claude', 'gemini', 'trechos'] as const;
  return {
    em_curso: true,
    aguardando_a_vez: false,
    etapas: nomes.map((etapa, i) => ({
      etapa,
      situacao: situacoes[i],
      motivo: situacoes[i] === 'falhou' ? `motivo do ${etapa}` : '',
    })),
    trechos_feitos: 0,
    trechos_total: 0,
    pode_repetir: false,
    ...resto,
  };
}

function desenhar(situacao: SituacaoDaCadeia | undefined, no = <Painel />): string {
  const qc = new QueryClient();
  if (situacao) qc.setQueryData(cadeiaKey('live'), situacao);
  return renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <ToastProvider>{no}</ToastProvider>
    </QueryClientProvider>,
  );
}

const Painel = () => <PainelDaCadeia projetoId="live">sem cadeia</PainelDaCadeia>;

beforeEach(() => repetir.mockReset());

describe('o painel da análise automática', () => {
  it('diz a etapa em curso e que dá para fechar a tela', () => {
    const html = desenhar(cadeia(['feita', 'rodando', 'pendente']));
    expect(html).toContain('Analisando a live');
    expect(html).toContain('pode fechar a tela');
    expect(html).toMatch(/Claude<\/span><span class="sr-only">: pronto/);
    expect(html).toMatch(/Gemini<\/span><span class="sr-only">: em andamento/);
    expect(html).not.toContain('Repetir o que faltou');
  });

  it('conta os trechos corte a corte', () => {
    const html = desenhar(
      cadeia(['feita', 'feita', 'rodando'], { trechos_feitos: 2, trechos_total: 7 }),
    );
    expect(html).toContain('Trechos do corte 3 de 7');
  });

  it('na fila atrás de outra live, diz que começa sozinha', () => {
    const html = desenhar(
      cadeia(['pendente', 'pendente', 'pendente'], { aguardando_a_vez: true }),
    );
    expect(html).toContain('Na fila para a análise');
    expect(html).toContain('começa sozinha');
  });

  it('com uma IA que falhou, mostra o motivo e oferece repetir', () => {
    const html = desenhar(
      cadeia(['falhou', 'feita', 'feita'], { em_curso: false, pode_repetir: true }),
    );
    expect(html).toContain('A análise ficou incompleta');
    expect(html).toContain('motivo do claude');
    expect(html).toContain('Repetir o que faltou');
  });

  it.each([
    ['ainda não respondeu', undefined],
    ['terminou', cadeia(['feita', 'feita', 'feita'], { em_curso: false })],
    ['espera o download', cadeia(['pendente', 'pendente', 'pendente'], { em_curso: false })],
    ['nunca foi pedida', { ...cadeia(['feita', 'feita', 'feita']), em_curso: false, etapas: [] }],
  ])('quando a cadeia %s, dá lugar ao aviso de sempre', (_caso, situacao) => {
    expect(desenhar(situacao)).toContain('sem cadeia');
  });
});

describe('acompanhar sem gesto na tela', () => {
  it('continua perguntando enquanto algo pode andar sozinho', () => {
    const parada = { em_curso: false };
    expect(cadeiaPodeAndar(cadeia(['pendente', 'pendente', 'pendente'], parada))).toBe(true);
    expect(cadeiaPodeAndar(cadeia(['feita', 'feita', 'feita'], parada))).toBe(false);
    expect(cadeiaPodeAndar(cadeia(['falhou', 'feita', 'feita'], parada))).toBe(false);
    expect(cadeiaPodeAndar(cadeia(['feita', 'feita', 'falhou'], parada))).toBe(true);
    expect(cadeiaPodeAndar(undefined)).toBe(false);
  });

  it('o marco muda a cada etapa e a cada corte com trechos', () => {
    const marcos = [
      cadeia(['rodando', 'pendente', 'pendente']),
      cadeia(['feita', 'rodando', 'pendente']),
      cadeia(['feita', 'feita', 'rodando']),
      cadeia(['feita', 'feita', 'rodando'], { trechos_feitos: 1 }),
    ].map(marcoDaCadeia);
    expect(new Set(marcos).size).toBe(4);
  });

  it('reler a live vence os cortes, o status e a lista de lives', () => {
    const qc = new QueryClient();
    const chaves = [['cortes', 'projeto', 'live'], ['projeto', 'live'], ['projetos']];
    chaves.forEach((chave) => qc.setQueryData(chave, {}));
    relerALive(qc, 'live');
    chaves.forEach((chave) => expect(qc.getQueryState(chave)?.isInvalidated).toBe(true));
  });
});

describe('os botões', () => {
  it('"Repetir o que faltou" pede ao backend e relê a cadeia', async () => {
    repetir.mockResolvedValue({ message: 'ok' });
    const qc = new QueryClient();
    qc.setQueryData(cadeiaKey('live'), cadeia(['falhou', 'feita', 'feita']));
    await new MutationObserver(qc, mutacaoDeRepetir(qc, 'live', vi.fn())).mutate();
    expect(repetir).toHaveBeenCalledWith('live');
    expect(qc.getQueryState(cadeiaKey('live'))?.isInvalidated).toBe(true);
  });

  it('a análise pedida pelo botão faz o quadro reler o que ainda falta', () => {
    const qc = new QueryClient();
    qc.setQueryData(cadeiaKey('live'), cadeia(['feita', 'falhou', 'feita']));
    opcoesDaAnaliseComAsDuas(qc, 'live', vi.fn()).onSuccess([]);
    expect(qc.getQueryState(cadeiaKey('live'))?.isInvalidated).toBe(true);
  });

  it('"As duas" confirma que começou e mostra o quadro da análise', async () => {
    pedir.mockResolvedValue({ message: 'Comecei a análise.' });
    const qc = new QueryClient();
    const avisar = vi.fn();
    qc.setQueryData(cadeiaKey('live'), cadeia(['feita', 'feita', 'feita'], { em_curso: false }));
    const pedido = new MutationObserver(qc, mutacaoDePedir(qc, 'live', avisar));
    await pedido.mutate({ usarDiarizacao: false, asDuas: true });
    expect(pedir).toHaveBeenCalledWith('live', false);
    expect(avisar).toHaveBeenCalledWith('Comecei a análise.', 'success');
    expect(qc.getQueryState(cadeiaKey('live'))?.isInvalidated).toBe(true);
  });

  it('"As duas" recusada diz o motivo', () => {
    const avisar = vi.fn();
    mutacaoDePedir(new QueryClient(), 'live', avisar).onError(new Error('sem transcrição'));
    expect(avisar).toHaveBeenCalledWith('sem transcrição', 'error');
  });

  it('a recusa do backend vira aviso, com o motivo dele', () => {
    const avisar = vi.fn();
    mutacaoDeRepetir(new QueryClient(), 'live', avisar).onError(new Error('já está em andamento'));
    expect(avisar).toHaveBeenCalledWith('já está em andamento');
  });

  it.each([
    [true, true],
    [false, false],
  ])('"Analisar a live" com a cadeia em curso=%s: travado=%s', (emCurso, travado) => {
    function Botao() {
      const acao = useAcaoDeAnalisar('live', true, () => {});
      return <BotaoAnalisarLive {...acao} desabilitado={false} />;
    }
    const situacao = cadeia(['rodando', 'pendente', 'pendente'], { em_curso: emCurso });
    expect(/<button[^>]*\sdisabled=""/.test(desenhar(situacao, <Botao />))).toBe(travado);
  });
});
