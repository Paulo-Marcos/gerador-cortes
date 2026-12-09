import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, it } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { esperarPrimarios } from '@/shared/qualidade/__tests__/primariosDaTela';
import { ConteudoDaBiblioteca, type EstadoDaBiblioteca } from '../BibliotecaPage';
import { projeto } from './fixtures/projetoDaSala';

// D-1165 (E-069 H-06): a Biblioteca passa pela régua `esperarPrimarios` (DIRECAO §5), a
// mesma que vale para todas as telas redesenhadas. O contador próprio do
// `primariaDaBiblioteca.test.tsx` segue ao lado; este é o que a catraca compartilha.

const nada = () => undefined;
const CASA = [
  projeto({ id: 'destaque', titulo_live: 'A live do destaque', data_live: '20261120', total_cortes: 6 }),
  projeto({ id: 'espera', titulo_live: 'Outra live', data_live: '20261118', total_cortes: 2, total_aprovados: 1 }),
];

function montar(estado: EstadoDaBiblioteca) {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter>
          <ConteudoDaBiblioteca estado={estado} />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

const cheio: EstadoDaBiblioteca = { tipo: 'cheio', projetos: CASA };

describe('a Biblioteca na régua umPrimarioPorTela', () => {
  it('cheia: a grade é tela de escolha, sem primária (D-1282: o "Continue" saiu com a sala)', () => {
    esperarPrimarios(montar(cheio), 'Biblioteca');
  });

  it('canal novo: uma primária acesa, "Baixar a live"', () => {
    esperarPrimarios(montar({ tipo: 'vazio', onBuscarLives: nada, onLigarCanal: nada }), 'BibliotecaVazia');
  });
});
