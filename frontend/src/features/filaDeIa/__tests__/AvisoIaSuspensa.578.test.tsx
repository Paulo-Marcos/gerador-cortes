import { MutationObserver, QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { isValidElement, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from '@/App';
import { Button } from '@/components/ui/button';
import type { SuspensaoDaIa } from '../api';
import { AvisoIaSuspensa, FaixaDaSuspensao } from '../AvisoIaSuspensa';
import { mutacaoDeRetomar, SUSPENSOES_KEY } from '../useSuspensoesDaIa';

// #578 (RN-52): o lote parou porque a IA falhou N vezes seguidas; a tela diz por quê e
// oferece o único jeito de continuar.

// O cliente gerado lê o endereço ao ser importado.
vi.hoisted(() => vi.stubEnv('VITE_API_URL', 'http://api.test/api'));

vi.mock('@/components/layout/AppShell', () => ({ AppShell: () => <nav data-casca="" /> }));

const CLAUDE: SuspensaoDaIa = {
  provider: 'claude',
  nome: 'Claude',
  falhas: 3,
  causa: 'timeout',
  mensagem: 'Claude CLI excedeu o timeout de 300s.',
  etapa: 'Gerando trechos a remover',
  desde: '2026-12-22T10:00:00Z',
};
const GEMINI: SuspensaoDaIa = { ...CLAUDE, provider: 'gemini', nome: 'Gemini' };

function desenhar(no: ReactNode, suspensoes: SuspensaoDaIa[]) {
  const cliente = new QueryClient();
  cliente.setQueryData(SUSPENSOES_KEY, { suspensoes });
  return renderToStaticMarkup(<QueryClientProvider client={cliente}>{no}</QueryClientProvider>);
}

/** O botão dentro da árvore que o componente devolve, para clicar sem navegador. */
function botaoDe(no: ReactNode): ReactElement<{ onClick: () => void }> | null {
  if (Array.isArray(no)) return no.map(botaoDe).find(Boolean) ?? null;
  if (!isValidElement<{ children?: ReactNode }>(no)) return null;
  if (no.type === Button) return no as ReactElement<{ onClick: () => void }>;
  return botaoDe(no.props.children);
}

afterEach(() => vi.unstubAllGlobals());

describe('o aviso da IA suspensa', () => {
  it('diz quem parou, quantas falhas foram, em que etapa e por quê', () => {
    const html = desenhar(<AvisoIaSuspensa />, [CLAUDE]);
    expect(html).toContain('Claude suspenso.');
    expect(html).toContain('3 chamadas seguidas falharam');
    expect(html).toContain('Gerando trechos a remover');
    expect(html).toContain('Claude CLI excedeu o timeout de 300s.');
    expect(html).toContain('Retomar o Claude');
  });

  it('com os dois suspensos, cada um tem o seu "Retomar"', () => {
    const html = desenhar(<AvisoIaSuspensa />, [CLAUDE, GEMINI]);
    expect(html).toContain('Retomar o Claude');
    expect(html).toContain('Retomar o Gemini');
  });

  it('aparece no App, antes da casca, e some quando nada está suspenso', () => {
    const html = desenhar(<App />, [CLAUDE]);
    expect(html.indexOf('Claude suspenso.')).toBeGreaterThan(-1);
    expect(html.indexOf('Claude suspenso.')).toBeLessThan(html.indexOf('data-casca'));
    expect(desenhar(<App />, [])).not.toContain('role="status"');
  });

  it('clicar em "Retomar" chama quem retoma, e a falha ao retomar aparece', () => {
    const aoRetomar = vi.fn();
    const props = { suspensao: CLAUDE, retomando: false, aoRetomar };
    botaoDe(FaixaDaSuspensao({ ...props, erro: null }))?.props.onClick();
    expect(aoRetomar).toHaveBeenCalledTimes(1);

    const html = renderToStaticMarkup(<FaixaDaSuspensao {...props} erro="sem conexão" />);
    expect(html).toContain('Não consegui retomar: sem conexão');
  });

  it('retomar pede ao backend o provider certo, e o aviso dele some sem recarregar', async () => {
    const pedidos: string[] = [];
    vi.stubGlobal('fetch', async (pedido: Request) => {
      pedidos.push(`${pedido.method} ${new URL(pedido.url).pathname}`);
      return new Response(JSON.stringify({ suspensoes: [CLAUDE] }));
    });
    const cliente = new QueryClient();
    cliente.setQueryData(SUSPENSOES_KEY, { suspensoes: [CLAUDE, GEMINI] });

    await new MutationObserver(cliente, mutacaoDeRetomar(cliente)).mutate('gemini');

    expect(pedidos).toEqual(['POST /api/fila-de-ia/gemini/retomar']);
    expect(cliente.getQueryData(SUSPENSOES_KEY)).toEqual({ suspensoes: [CLAUDE] });
  });
});
