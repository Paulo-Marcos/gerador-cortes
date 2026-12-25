import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { GuardarParaTema } from '@/features/editor/temas/GuardarParaTema';
import { LinkDosTemas } from '@/features/editor/temas/LinkDosTemas';
import type { Corte } from '@/types/models';

// RN-63: o menu, o Ctrl K e o painel do editor apontam para /temas. Sem a rota, ou sem o link
// na mão do painel, eles falhariam calados: `verTemas` é opcional e o endereço é só texto.

vi.mock('@/components/ui/popover', () => {
  const Passa = ({ children }: { children?: ReactNode }) => <>{children}</>;
  return { Popover: Passa, PopoverTrigger: Passa, PopoverFechar: Passa, PopoverContent: Passa };
});

const fonte = (caminho: string) =>
  readFileSync(resolve(__dirname, '../../..', caminho), 'utf-8').replace(/\s+/g, ' ');

it('a rota /temas abre a página dos temas', () => {
  const rotas = fonte('routes.tsx');
  expect(rotas).toContain(
    "const TemasPage = lazy(() => import('@/features/temas/TemasPage').then((m) => ({ default: m.TemasPage })), );",
  );
  expect(rotas).toContain("{ path: 'temas', element: <TemasPage /> }");
});

it('o painel aberto mostra o caminho que recebe', () => {
  const corte = { id: 'c1', inicio_seg: 0, fim_seg: 60, desvios: [] } as unknown as Corte;
  const html = renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter>
          <GuardarParaTema corte={corte} currentTime={0} verTemas={<LinkDosTemas />} />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
  expect(html).toMatch(/<a [^>]*href="\/temas"[^>]*>Ver todos os temas<\/a>/);
});

it('o editor entrega ao painel o link dos temas', () => {
  const [painel] = fonte('features/editor/EditorPage.tsx').match(/<GuardarParaTema .*?\/>}/) ?? [];
  expect(painel).toContain('verTemas={<LinkDosTemas />}');
});
