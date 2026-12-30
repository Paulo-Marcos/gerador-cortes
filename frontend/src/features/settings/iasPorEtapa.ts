import { useQuery } from '@tanstack/react-query';
import type { EtapaDeIa, IasPorEtapa } from '@/lib/iaPorEtapa';
import { settingsApi, type IaDaEtapa } from './api';

export const CHAVE_IAS_POR_ETAPA = ['ias-por-etapa'];

// Quem lê mora na raiz do app, que não remonta: sem reler, o destaque dos botões ficaria
// velho depois de trocar de canal, ou nunca apareceria se a API falhasse na abertura.
const RELER_MS = 60_000;
const TENTAR_DE_NOVO_MS = 10_000;
export const quandoReler = (falhou: boolean) => (falhou ? TENTAR_DE_NOVO_MS : RELER_MS);

export const useIasPorEtapa = () =>
  useQuery({
    queryKey: CHAVE_IAS_POR_ETAPA,
    queryFn: settingsApi.obterIasPorEtapa,
    refetchInterval: (query) => quandoReler(query.state.status === 'error'),
  });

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
