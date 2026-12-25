import { useState } from 'react';
import type { QueryClient } from '@tanstack/react-query';
import { channelsApi, type ListaCanaisResponse } from './api/canais';
import { CANAIS_KEY, useCanais } from './useChannels';

// RN-31: o envio lê o login do canal ativo na hora de subir. A tela guarda o canal que o
// operador teve à vista e o compara com o ativo logo antes de enviar.

export type CanalDoEnvio = Pick<ListaCanaisResponse['canais'][number], 'id' | 'nome' | 'handle'>;
/** `null`: não há canal ativo. `undefined`: a lista ainda não chegou. */
export type CanalAVista = CanalDoEnvio | null | undefined;

export const nomeDo = (canal: CanalDoEnvio) => canal.nome || canal.id;
export const ativoDe = (lista: ListaCanaisResponse): CanalDoEnvio | null => lista.canais.find((c) => c.ativo) ?? null;

/** Por que não enviar, comparando o canal conferido com o ativo agora; `null` quando pode ir. */
export function motivoParaNaoEnviar(conferido: CanalAVista, agora: CanalAVista): string | null {
  if (!agora) return 'Nenhum canal ativo, então não há em que conta publicar. Nada foi enviado: ative um canal na tela de Canais.';
  if (conferido?.id === agora.id) return null;
  return `O canal ativo agora é ${nomeDo(agora)}. Nada foi enviado: confira o destino e publique de novo.`;
}

/**
 * O canal que a janela mostra, parado enquanto ela está aberta: relida por trás, a lista trocaria
 * o nome sem aviso, e o clique já a caminho sairia no canal novo. `ver` o atualiza depois da recusa.
 */
export function useCanalVisto(aberto: boolean) {
  const canais = useCanais();
  const semLista = canais.isError ? null : undefined;
  const ativo: CanalAVista = canais.data ? ativoDe(canais.data) : semLista;
  const [visto, ver] = useState<CanalAVista>();
  if (!aberto && visto !== undefined) ver(undefined);
  if (aberto && visto === undefined && ativo !== undefined && !canais.isFetching) ver(ativo);
  return { canal: visto === undefined ? ativo : visto, ver };
}

/** O que a janela entrega ao envio: o canal à vista e como atualizá-lo depois da recusa. */
export type DestinoVisto = ReturnType<typeof useCanalVisto>;

/** Relê o canal ativo e recusa o envio, com o motivo, se ele não for o que o operador viu. */
export async function conferirCanalVisto(
  cliente: QueryClient,
  visto: CanalAVista,
  ver?: (canal: CanalAVista) => void,
): Promise<void> {
  const lista = await cliente
    .fetchQuery({ queryKey: CANAIS_KEY, queryFn: channelsApi.listar, staleTime: 0, retry: false })
    .catch(() => {
      throw new Error('Não consegui confirmar o canal de destino. Nada foi enviado.');
    });
  const agora = ativoDe(lista);
  const motivo = motivoParaNaoEnviar(visto, agora);
  if (!motivo) return;
  ver?.(agora);
  throw new Error(motivo);
}

/**
 * A conferência de quem mostra o destino por `useCanalVisto`. Enquanto a lista de canais nunca
 * chegou, a tela não mostrou canal nenhum e não há com o que comparar: o envio segue.
 */
export async function conferirDestinoVisto(cliente: QueryClient, destino?: DestinoVisto): Promise<void> {
  if (destino?.canal !== undefined) await conferirCanalVisto(cliente, destino.canal, destino.ver);
}
