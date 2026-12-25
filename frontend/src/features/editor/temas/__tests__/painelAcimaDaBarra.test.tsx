import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import type { Corte } from '@/types/models';
import { GuardarParaTema } from '../GuardarParaTema';

// A 1366×768 o painel cobria "Riscar corte" e "Aprovar corte". A barra começa a 74 px do pé
// da janela (medido no navegador): o painel precisa parar antes, e a altura dele segue o
// espaço que o Radix calcula com esta folga.
const ALTURA_DA_BARRA = 74;

const recebido = vi.hoisted(() => ({ folga: 0, classes: '' }));
vi.mock('@/components/ui/popover', () => {
  const Passa = ({ children }: { children?: ReactNode }) => <>{children}</>;
  return {
    Popover: Passa,
    PopoverTrigger: Passa,
    PopoverFechar: Passa,
    PopoverContent: ({ collisionPadding, className }: { collisionPadding?: { bottom: number }; className: string }) => {
      recebido.folga = collisionPadding?.bottom ?? 0;
      recebido.classes = className;
      return null;
    },
  };
});

it('o painel aberto não cobre a barra de ação do corte', () => {
  const corte = { id: 'c1', inicio_seg: 0, fim_seg: 60, desvios: [] } as unknown as Corte;
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider><GuardarParaTema corte={corte} currentTime={0} /></ToastProvider>
    </QueryClientProvider>,
  );
  expect(recebido.folga).toBeGreaterThanOrEqual(ALTURA_DA_BARRA);
  expect(recebido.classes).toContain('max-h-[var(--radix-popover-content-available-height)]');
});
