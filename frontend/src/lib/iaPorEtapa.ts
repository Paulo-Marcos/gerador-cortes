import { createContext, useContext } from 'react';
import { IA_DE_FABRICA, type ProviderIA } from './providerIa';

// RN-89: a IA que o canal escolheu para cada etapa, para os botões destacarem a que
// atende e o "gerando…" girar na certa. Quem DECIDE é o backend: pedido sem `provider`
// usa a da etapa. Aqui só se mostra; a tela manda `provider` quando o operador clica
// numa IA pelo nome.

export type EtapaDeIa =
  | 'analise'
  | 'trechos'
  | 'assuntos'
  | 'resumo_da_live'
  | 'avaliacao_do_bruto'
  | 'cenas'
  | 'metadados'
  | 'thumbnail'
  | 'capa_tiktok'
  | 'shorts'
  | 'gancho'
  | 'post_do_short'
  | 'capa_do_short'
  | 'padroes_de_thumbnail'
  | 'sentimento'
  | 'novidades';

export interface EscolhaDaEtapa {
  /** O que está escolhido: uma IA, `as_duas` ou `quem_propos`. */
  valor: string;
  /** Quem atende um clique sem escolha. */
  ia: ProviderIA;
}

export type IasPorEtapa = Partial<Record<EtapaDeIa, EscolhaDaEtapa>>;

/** Vazio até a configuração chegar: nenhum botão destaca um palpite. */
export const ContextoDasIas = createContext<IasPorEtapa>({});

export function useEscolhaDaEtapa(etapa: EtapaDeIa | undefined): EscolhaDaEtapa | null {
  const ias = useContext(ContextoDasIas);
  return (etapa && ias[etapa]) ?? null;
}

/** Quem está gerando quando o pedido não disse a IA (gesto automático, clique simples). */
export function useIaDaEtapa(etapa: EtapaDeIa): ProviderIA {
  return useEscolhaDaEtapa(etapa)?.ia ?? IA_DE_FABRICA;
}
