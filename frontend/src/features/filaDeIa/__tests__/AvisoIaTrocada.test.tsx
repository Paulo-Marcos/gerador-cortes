import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import App from '@/App';
import { AvisoIaTrocada, TROCAS_KEY } from '../AvisoIaTrocada';

// RN-90: a outra IA fez no lugar da escolhida; a tela diz qual fez, o quê e por quê.

vi.mock('@/components/layout/AppShell', () => ({ AppShell: () => <nav data-casca="" /> }));

const AVISO = 'O Claude está no limite; o Gemini fez: Cenas (2).';

function desenhar(no: React.ReactNode, avisos: string[]) {
  const cliente = new QueryClient();
  cliente.setQueryData(TROCAS_KEY, { avisos });
  return renderToStaticMarkup(<QueryClientProvider client={cliente}>{no}</QueryClientProvider>);
}

describe('o aviso da IA trocada', () => {
  it('diz quem fez e por quê, e fica até o "Entendi"', () => {
    const html = desenhar(<AvisoIaTrocada />, [AVISO]);
    expect(html).toContain(AVISO);
    expect(html).toContain('Entendi');
  });

  it('sem troca, não ocupa espaço', () => {
    expect(desenhar(<AvisoIaTrocada />, [])).toBe('');
  });

  it('aparece em qualquer tela, acima da casca', () => {
    const html = desenhar(<App />, [AVISO]);
    expect(html.indexOf(AVISO)).toBeGreaterThan(-1);
    expect(html.indexOf(AVISO)).toBeLessThan(html.indexOf('data-casca'));
  });
});
