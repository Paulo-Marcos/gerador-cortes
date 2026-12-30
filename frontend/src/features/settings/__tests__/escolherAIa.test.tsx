import { environmentManager, QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, useNavigate } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { useIaDaEtapa } from '@/lib/iaPorEtapa';
import { IaPorEtapa } from '../IaPorEtapa';
import { quandoReler } from '../iasPorEtapa';
import { ProvedorDasIas } from '../ProvedorDasIas';
import { useReleituraDasIas } from '../useReleituraDasIas';

// RN-89, com o React de verdade: o clique grava, e o que foi gravado chega aos botões.

const h = vi.hoisted(() => ({ ler: vi.fn(), gravar: vi.fn() }));
vi.mock('../api', () => ({ settingsApi: { obterIasPorEtapa: h.ler, gravarIasPorEtapa: h.gravar } }));
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: () => undefined }) }));

const etapa = (key: string, ia: string) => ({
  key,
  grupo: 'Corte',
  rotulo: key,
  descricao: '',
  valor: ia,
  padrao: 'claude',
  opcoes: ['claude', 'gemini'],
  ia_do_clique: ia,
});
const com = (cenas: string) => ({ etapas: [etapa('cenas', cenas), etapa('trechos', 'claude')] });

let tela: ReturnType<typeof montarComElementos>;
let navegar: ReturnType<typeof useNavigate>;

function Botoes() {
  navegar = useNavigate();
  useReleituraDasIas();
  return <i>cenas com o {useIaDaEtapa('cenas')}</i>;
}

async function abrir() {
  tela = montarComElementos(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <ProvedorDasIas>
          <Botoes />
          <IaPorEtapa />
        </ProvedorDasIas>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await assentar();
}

const clicar = (rotulo: string) => tela.disparar(tela.botao(rotulo), 'onClick');

beforeEach(() => {
  h.ler.mockReset().mockResolvedValue(com('claude'));
  h.gravar.mockReset().mockResolvedValue(com('gemini'));
});
afterEach(() => tela.limpar());

describe('a escolha feita na tela', () => {
  it('clicar numa IA grava só aquela etapa, e os botões passam a segui-la', async () => {
    await abrir();
    expect(tela.texto()).toContain('cenas com o claude');

    await clicar('Gemini'); // o primeiro é o da primeira etapa, Cenas

    expect(h.gravar.mock.calls[0][0]).toEqual({ cenas: 'gemini' });
    expect(tela.texto()).toContain('cenas com o gemini');
  });

  it.each([
    ['Tudo no Claude', 'claude'],
    ['Tudo no Gemini', 'gemini'],
    ['Voltar ao de fábrica', ''],
  ])('"%s" grava o mesmo em todas', async (rotulo, valor) => {
    await abrir();
    await clicar(rotulo);
    expect(h.gravar.mock.calls[0][0]).toEqual({ cenas: valor, trechos: valor });
  });
});

describe('o destaque não fica velho', () => {
  it('abrir outra tela relê a escolha, que pode ter mudado noutra aba', async () => {
    await abrir();
    h.ler.mockResolvedValue(com('gemini'));

    navegar('/outra-tela');
    await assentar();

    expect(tela.texto()).toContain('cenas com o gemini');
  });

  it('com a API fora do ar na abertura, tenta de novo sozinho', async () => {
    // Sem `window` na carga, o react-query se acha num servidor e nunca repete a leitura.
    environmentManager.setIsServer(() => false);
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
    try {
      h.ler.mockRejectedValue(new Error('fora do ar'));
      await abrir();
      expect(tela.texto()).toContain('Não consegui ler as escolhas');

      h.ler.mockResolvedValue(com('gemini'));
      vi.advanceTimersByTime(quandoReler(true));
      await assentar();

      expect(tela.texto()).toContain('cenas com o gemini');
      expect(quandoReler(true)).toBeLessThan(quandoReler(false));
    } finally {
      vi.useRealTimers();
      environmentManager.setIsServer(() => true);
    }
  });
});
