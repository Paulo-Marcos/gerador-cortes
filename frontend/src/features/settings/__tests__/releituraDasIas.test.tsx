import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { IaPorEtapa } from '../IaPorEtapa';
import { CHAVE_IAS_POR_ETAPA } from '../iasPorEtapa';

// RN-89: a tela relê a escolha sozinha, e isso não pode desfazer nem esconder o que o operador vê.

const h = vi.hoisted(() => ({ ler: vi.fn(), gravar: vi.fn() }));
vi.mock('../api', () => ({ settingsApi: { obterIasPorEtapa: h.ler, gravarIasPorEtapa: h.gravar } }));
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: () => undefined }) }));

const com = (valor: string) => ({
  etapas: [
    { key: 'cenas', grupo: 'Corte', rotulo: 'Cenas', descricao: '', valor, padrao: 'claude', opcoes: ['claude', 'gemini'], ia_do_clique: valor },
  ],
  troca_sozinha: true,
});

let cliente: QueryClient;
let tela: ReturnType<typeof montarComElementos>;

async function abrir() {
  cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  tela = montarComElementos(
    <QueryClientProvider client={cliente}>
      <IaPorEtapa />
    </QueryClientProvider>,
  );
  await assentar();
}

const escolhida = () =>
  tela.achar((n) => n.props.role === 'radio' && n.props['aria-checked'] === true).map((n) => n.textContent.trim());

beforeEach(() => {
  h.ler.mockReset().mockResolvedValue(com('claude'));
  h.gravar.mockReset().mockResolvedValue(com('gemini'));
});
afterEach(() => tela.limpar());

describe('a releitura da escolha', () => {
  it('a leitura que saiu antes de gravar não traz a escolha antiga de volta', async () => {
    await abrir();
    let soltar: (lido: unknown) => void = () => undefined;
    h.ler.mockReturnValue(new Promise((pronto) => (soltar = pronto)));
    void cliente.invalidateQueries({ queryKey: CHAVE_IAS_POR_ETAPA });
    await assentar();

    await tela.disparar(tela.botao('Gemini'), 'onClick');
    soltar(com('claude'));
    await assentar();

    expect(escolhida()).toEqual(['Gemini']);
  });

  it('se ela falha com a lista na tela, a lista e os botões continuam', async () => {
    await abrir();
    h.ler.mockRejectedValue(new Error('fora do ar'));
    await cliente.invalidateQueries({ queryKey: CHAVE_IAS_POR_ETAPA });
    await assentar();

    expect(tela.texto()).not.toContain('Não consegui ler');
    expect(tela.botao('Tudo no Gemini')).toBeTruthy();
    expect(escolhida()).toEqual(['Claude']);
  });

  it('sem lista nenhuma, diz que tenta de novo sozinha', async () => {
    h.ler.mockRejectedValue(new Error('fora do ar'));
    await abrir();
    expect(tela.texto()).toContain('Não consegui ler as escolhas. Tento de novo em instantes.');
  });
});
