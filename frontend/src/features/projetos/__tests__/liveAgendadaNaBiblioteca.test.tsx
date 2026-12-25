import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import type { Projeto } from '@/types/models';
import { contarAgendados } from '../contarAgendados';
import { ProjetoCardAp } from '../ProjetoCardAp';
import { proximoPasso } from '../proximoPasso';
import { cabecalhoDaBiblioteca } from '../regrasDaBiblioteca';
import { projeto } from './fixtures/projetoDaSala';

// A mesma pergunta da tela da live, no card: enviado com data marcada não está no ar.

const enviada = (publicos: number, proxima: string | null) =>
  projeto({
    total_cortes: 3,
    total_aprovados: 3,
    total_video_pronto: 3,
    total_com_meta: 3,
    total_publicados: 3,
    total_publicos: publicos,
    proxima_publicacao: proxima,
  } as Partial<Projeto>);
const todaAgendada = enviada(0, '2999-01-01T15:00:00Z');
const emParte = enviada(2, '2999-01-01T15:00:00Z');
const noAr = enviada(3, null);

const cartao = (p: Projeto) =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter>
          <ProjetoCardAp projeto={p} />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );

describe('a live agendada na Biblioteca', () => {
  it('conta os agendados pelo que o backend já separa', () => {
    expect([todaAgendada, emParte, noAr].map(contarAgendados)).toEqual([3, 1, 0]);
  });

  it('sem data por vir, a diferença entre enviados e públicos não vira agendado', () => {
    expect(contarAgendados(enviada(1, null))).toBe(0);
  });

  it('o card separa no ar de agendado, e o selo acompanha', () => {
    expect(cartao(todaAgendada)).toContain('3 cortes · 0 no ar · 3 agendados');
    expect(cartao(todaAgendada)).toContain('Agendada');
    expect(cartao(emParte)).toContain('2 no ar · 1 agendado<');
    expect(cartao(noAr)).toContain('3 cortes · 3 no ar');
    expect(cartao(noAr)).not.toContain('gendad');
  });

  it('o próximo passo e a saudação não afirmam que está tudo no ar', () => {
    expect([todaAgendada, noAr].map((p) => proximoPasso(p).texto)).toEqual(['Ver os cortes agendados', 'Ver os cortes no ar']);
    const frase = (p: Projeto) => JSON.stringify(cabecalhoDaBiblioteca(new Date(2026, 10, 28, 10), 'Ana', [p]));
    expect(frase(emParte)).toContain('Tudo no ar ou agendado.');
    expect(frase(noAr)).toContain('Tudo no ar.');
  });
});
