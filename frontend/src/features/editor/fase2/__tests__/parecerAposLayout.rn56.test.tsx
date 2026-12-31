import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import type { Projeto } from '@/types/models';
import { chaveDoParecer } from '../../api/sincroniaPorParte';

// RN-56: a aba Layout e o parecer ficam na mesma tela. Salvo o lugar da webcam, o parecer é relido.

vi.mock('@/features/editor/api/cortes', () => ({
  cortesApi: { atualizarCorte: vi.fn(async (id: string) => ({ id })) },
}));
const { useAtualizarCorte } = await import('../../useCortes');
const { guardarPadraoSalvo } = await import('../useGravarLayout');

function comPareceres() {
  const cliente = new QueryClient();
  for (const id of ['c1', 'c2']) cliente.setQueryData([...chaveDoParecer(id), 'pronto'], {});
  return cliente;
}
const relidos = (cliente: QueryClient) =>
  ['c1', 'c2'].filter((id) => cliente.getQueryState([...chaveDoParecer(id), 'pronto'])?.isInvalidated);

async function gravarNoCorte(patch: Record<string, unknown>) {
  const cliente = comPareceres();
  let gravar: ReturnType<typeof useAtualizarCorte> | undefined;
  function Sonda(): ReactNode {
    gravar = useAtualizarCorte('c1', 'p1');
    return null;
  }
  renderToStaticMarkup(<QueryClientProvider client={cliente}><Sonda /></QueryClientProvider>);
  await gravar!.mutateAsync(patch);
  return relidos(cliente);
}

describe('o parecer da sincronia depois de salvar o layout', () => {
  it('o layout do corte relê o parecer dele, e só o dele', async () => {
    expect(await gravarNoCorte({ layout_youtube: { compartilhada: null } })).toEqual(['c1']);
  });

  it('o que não é layout não relê nada', async () => {
    expect(await gravarNoCorte({ status: 'aprovado' })).toEqual([]);
  });

  it('o padrão da live vale para todos os cortes', () => {
    const cliente = comPareceres();
    const salvo = { id: 'p1' } as Projeto;
    guardarPadraoSalvo(cliente, 'p1', salvo);
    expect(cliente.getQueryData(['projeto', 'p1'])).toBe(salvo);
    expect(relidos(cliente)).toEqual(['c1', 'c2']);
  });
});
