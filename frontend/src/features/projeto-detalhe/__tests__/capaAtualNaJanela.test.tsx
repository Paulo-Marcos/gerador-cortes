import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, type ReactNode } from 'react';
import { afterEach, beforeEach, expect, it } from 'vitest';
import { Miniatura } from '@/components/ui/miniatura';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { dosTipo, elementos, type Props } from '@/features/editor/__tests__/telaSemDom';
import { exportStatusKey } from '@/shared/chavesDeCache';
import type { StatusExportCorte } from '@/types/models';
import { CapaDoEnvio } from '../CapaDoEnvio';

// RN-51: o YouTube recebe a capa atual, e a janela do lote mostra essa mesma imagem.

let corte: StatusExportCorte;
let arvore: ReactNode;
let cliente: QueryClient;
let limpar: () => Promise<void>;
let relidoEm: number;

const reler = async (campos: Partial<StatusExportCorte> = {}) => {
  corte = { ...corte, ...campos };
  act(() => void cliente.setQueryData(exportStatusKey('p1'), { cortes: [corte] }, { updatedAt: ++relidoEm }));
  await assentar();
};
beforeEach(async () => {
  corte = { corte_id: 'c1', numero: 4, thumbnail_path: 'thumbnails/nova.png', video_pronto: true } as StatusExportCorte;
  relidoEm = 1;
  cliente = new QueryClient();
  function Sonda() {
    arvore = CapaDoEnvio({ projetoId: 'p1', corte });
    return null;
  }
  ({ limpar } = montar(<QueryClientProvider client={cliente}><Sonda /></QueryClientProvider>));
  await assentar();
});
afterEach(() => limpar());

const capa = () => dosTipo(arvore, Miniatura)[0]?.props as (Props & { src: string; alt: string; onError: () => void }) | undefined;
const semCapa = () => elementos(arvore).some((e) => e.props.children === 'Sem capa');

it('mostra a capa atual, e não a cópia que o render deixou no pacote', () => {
  expect(capa()?.src).toMatch(/\/p1\/thumbnails\/nova\.png$/);
  expect(capa()?.alt).toBe('Capa do corte 4');
});

it('trocada com a janela aberta, passa a mostrar a nova', async () => {
  await reler({ thumbnail_path: 'thumbnails/outra.png' });
  expect(capa()?.src).toContain('/thumbnails/outra.png');
});

it('regravada no mesmo arquivo, fura a imagem guardada pelo navegador', async () => {
  await reler();
  const antes = capa()?.src;
  await reler();
  expect(capa()?.src).not.toBe(antes);
});

it('a que não carrega vira "Sem capa", sem cair na antiga, e tenta de novo na releitura', async () => {
  capa()!.onError();
  await assentar();
  expect(capa()).toBeUndefined();
  expect(semCapa()).toBe(true);

  await reler();
  expect(capa()?.src).toContain('/thumbnails/nova.png');
});

it('sem capa gravada, diz "Sem capa"', async () => {
  await reler({ thumbnail_path: null });
  expect(semCapa()).toBe(true);
});
