import { useQuery } from '@tanstack/react-query';
import type { EtapaDeIa, IasPorEtapa } from '@/lib/iaPorEtapa';
import { settingsApi, type IaDaEtapa } from './api';

export const CHAVE_IAS_POR_ETAPA = ['ias-por-etapa'];

export const useIasPorEtapa = () =>
  useQuery({ queryKey: CHAVE_IAS_POR_ETAPA, queryFn: settingsApi.obterIasPorEtapa });

export function mapaDasIas(etapas: IaDaEtapa[]): IasPorEtapa {
  return Object.fromEntries(
    etapas.map((e) => [e.key as EtapaDeIa, { valor: e.valor, ia: e.ia_do_clique }]),
  );
}

/** As etapas na ordem do trabalho, juntas pelo grupo que o backend dá. */
export function porGrupo(etapas: IaDaEtapa[]): Array<{ grupo: string; etapas: IaDaEtapa[] }> {
  const grupos = new Map<string, IaDaEtapa[]>();
  for (const etapa of etapas) grupos.set(etapa.grupo, [...(grupos.get(etapa.grupo) ?? []), etapa]);
  return [...grupos].map(([grupo, doGrupo]) => ({ grupo, etapas: doGrupo }));
}

/** O pedido do "mudar tudo de uma vez"; vazio devolve a etapa ao padrão de fábrica. */
export function todasCom(etapas: IaDaEtapa[], ia: 'claude' | 'gemini' | ''): Record<string, string> {
  return Object.fromEntries(etapas.map((e) => [e.key, ia]));
}
