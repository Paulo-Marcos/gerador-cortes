import { useSyncExternalStore } from 'react';

// Quantas gravações saíram e ainda não voltaram. Recarregar a página corta as que esperam a vez no
// navegador, e o `isMutating` do TanStack não vê as feitas fora do `useMutation` (o lote de
// aprovação dispara um pedido por corte). A conta mora no cliente da API, por onde todas passam.

const LEITURAS = new Set(['GET', 'HEAD']);
const ouvintes = new Set<() => void>();
let emVoo = 0;

function mudar(quanto: 1 | -1) {
  emVoo += quanto;
  ouvintes.forEach((avisar) => avisar());
}

export async function contarEscrita(metodo: string, pedir: () => Promise<Response>): Promise<Response> {
  if (LEITURAS.has(metodo)) return pedir();
  mudar(1);
  try {
    return await pedir();
  } finally {
    mudar(-1);
  }
}

export const escritasEmVoo = (): number => emVoo;

function assinar(avisar: () => void): () => void {
  ouvintes.add(avisar);
  return () => ouvintes.delete(avisar);
}

export const useEscritasEmVoo = (): number => useSyncExternalStore(assinar, escritasEmVoo, escritasEmVoo);
