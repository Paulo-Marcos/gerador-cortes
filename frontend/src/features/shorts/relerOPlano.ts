import { useState } from 'react';
import type { Query, QueryClient } from '@tanstack/react-query';
import type { PlanoDesenhavel } from './shortsApi';
import type { LeituraDoPlano } from './useTamanhoDoPalco';

/** As primeiras leituras em voo que já têm releitura marcada: uma basta, por mais que se grave. */
const comReleitura = new WeakSet<Query>();

/**
 * Relê o plano desenhado depois de uma gravação: o que foi pedido antes dela não vale.
 *
 * A PRIMEIRA leitura de um trecho não se cancela: ela termina, aparece, e só então se relê. Montar
 * o palco pode levar mais que o intervalo entre dois ajustes (RN-62), e cancelada a cada gravação
 * ela nunca chegava: quem editava sem parar ficava sem prévia.
 */
export function relerOPlano(qc: QueryClient, planos: readonly unknown[]): void {
  for (const query of qc.getQueryCache().findAll({ queryKey: planos })) {
    const exata = { queryKey: query.queryKey, exact: true };
    const reler = () => {
      comReleitura.delete(query);
      void qc.invalidateQueries(exata);
    };
    const primeira = query.state.data === undefined && query.state.fetchStatus === 'fetching';
    if (primeira && query.promise) {
      if (comReleitura.has(query)) continue;
      comReleitura.add(query);
      query.promise.then(reler, reler);
      continue;
    }
    void qc.cancelQueries(exata);
    reler();
  }
}

/**
 * O plano para MOSTRAR: enquanto o novo não chega, segue o último deste mesmo trecho.
 *
 * Só para a prévia. Quem calcula o próximo ajuste usa o plano de verdade: partir das janelas do
 * arranjo anterior gravaria o tamanho errado.
 */
export function useUltimoPlano(
  shortId: string | undefined,
  plano: PlanoDesenhavel | null | undefined,
  leitura?: Pick<LeituraDoPlano, 'isError'>,
): PlanoDesenhavel | null {
  const [ultimo, setUltimo] = useState<{ shortId?: string; plano: PlanoDesenhavel } | null>(null);
  if (plano && (ultimo?.plano !== plano || ultimo.shortId !== shortId)) setUltimo({ shortId, plano });
  if (plano) return plano;
  return !leitura?.isError && ultimo?.shortId === shortId ? (ultimo?.plano ?? null) : null;
}
