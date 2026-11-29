// D-1135: quem usa o Claro entra no Kit, sai, e a tela continua clara.
//
// O vitest roda sem DOM e o `renderToStaticMarkup` não dispara efeitos. Aqui o `useEffect`
// só anota cada efeito, na ordem em que a árvore desenha; o teste os dispara contra um
// `document` de mentira e depois chama as limpezas na mesma ordem, que é a do React entre
// seções irmãs.

import { renderToStaticMarkup } from 'react-dom/server';
import { afterAll, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import UpgradeKitPage from '../UpgradeKitPage';

const efeitos = vi.hoisted(() => [] as Array<() => unknown>);

vi.mock('react', async (original) => {
  const react = await original<typeof import('react')>();
  return { ...react, useEffect: (efeito: () => unknown) => void efeitos.push(efeito) };
});
vi.mock('@/lib/miniaturaDaCapa', () => ({ miniaturaDaCapa: () => Promise.resolve(null) }));

afterAll(() => vi.unstubAllGlobals());

it('sai do Kit no Claro e a tela continua clara', () => {
  let tema: string | null = 'light';
  vi.stubGlobal('document', {
    documentElement: {
      getAttribute: () => tema,
      setAttribute: (_nome: string, valor: string) => void (tema = valor),
      removeAttribute: () => void (tema = null),
    },
    createElement: () => ({ getContext: () => null }),
    querySelector: () => null,
  });
  renderToStaticMarkup(
    <ToastProvider>
      <TooltipProvider>
        <UpgradeKitPage />
      </TooltipProvider>
    </ToastProvider>,
  );

  const limpezas = efeitos.map((efeito) => efeito());
  expect(tema, 'dentro do Kit o padrão é o Escuro').toBe('dark');

  for (const limpar of limpezas) if (typeof limpar === 'function') limpar();
  expect(tema).toBe('light');
});
