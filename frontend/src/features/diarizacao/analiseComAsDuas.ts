import type { ProviderIA } from '@/lib/providerIa';
import { mensagemErro } from '@/lib/mensagemErro';

// D-977: a análise da live com as duas IAs, uma depois da outra.
//
// A análise é aditiva (D-298): os cortes do Gemini somam aos do Claude, e um
// corte que começa quase no mesmo ponto de um já criado é pulado. O operador
// fica com o melhor de cada uma e remove na avaliação o que não servir.
// Em fila, não em paralelo: as duas gravam no mesmo projeto, e a segunda
// precisa ver os cortes da primeira para pular as quase-duplicatas.

export const ORDEM_DAS_DUAS: ProviderIA[] = ['claude', 'gemini'];

const NOME: Record<ProviderIA, string> = { claude: 'Claude', gemini: 'Gemini' };

export type DesfechoDaAnalise =
  | { provider: ProviderIA; ok: true; totalCortes: number; aviso?: string }
  | { provider: ProviderIA; ok: false; erro: string };

/** O que a rota da análise devolve e o aviso do fim lê. */
export interface RespostaDaAnalise {
  total_cortes?: number | null;
  aviso_transcricao?: string | null;
}

type TomDoAviso = 'success' | 'warning' | 'error';

/**
 * D-1284: a análise criou os cortes, mas a legenda que ela baixou de novo no fim
 * veio sem fala (RN-47). O motivo vai junto do total, em vez de virar um 500.
 */
export function comAvisoDaTranscricao(texto: string, aviso?: string | null): string {
  return aviso ? `${texto} A transcrição dos cortes não foi refeita. ${aviso}` : texto;
}

/** O aviso da análise com uma IA só. */
export function avisoDaAnalise(
  via: string,
  resposta: RespostaDaAnalise,
): { texto: string; tom: TomDoAviso } {
  const texto = `Análise via ${via} concluída: ${resposta.total_cortes ?? 0} corte(s).`;
  return {
    texto: comAvisoDaTranscricao(texto, resposta.aviso_transcricao),
    tom: resposta.aviso_transcricao ? 'warning' : 'success',
  };
}

/**
 * Roda a análise com cada IA, em ordem. Uma que falha (cota, CLI fora do ar)
 * não impede a outra: o desfecho de cada uma volta para o aviso.
 */
export async function analisarComAsDuas(
  analisar: (provider: ProviderIA) => Promise<RespostaDaAnalise>,
  aoComecar: (provider: ProviderIA) => void = () => {},
): Promise<DesfechoDaAnalise[]> {
  const desfechos: DesfechoDaAnalise[] = [];
  for (const provider of ORDEM_DAS_DUAS) {
    aoComecar(provider);
    try {
      const resposta = await analisar(provider);
      const aviso = resposta.aviso_transcricao;
      desfechos.push({
        provider,
        ok: true,
        totalCortes: resposta.total_cortes ?? 0,
        ...(aviso ? { aviso } : {}),
      });
    } catch (erro) {
      const motivo = mensagemErro(erro, 'erro desconhecido');
      desfechos.push({ provider, ok: false, erro: motivo });
    }
  }
  return desfechos;
}

/** O aviso do fim: quantos cortes cada IA trouxe, ou por que falhou. */
export function avisoDasDuas(desfechos: DesfechoDaAnalise[]): {
  texto: string;
  tom: TomDoAviso;
} {
  const partes = desfechos.map((d) =>
    d.ok
      ? `${NOME[d.provider]} trouxe ${d.totalCortes} corte(s)`
      : `${NOME[d.provider]} falhou (${d.erro})`,
  );
  // As duas baixam a mesma legenda: o mesmo motivo aparece uma vez só.
  const avisos = [...new Set(desfechos.flatMap((d) => (d.ok && d.aviso ? [d.aviso] : [])))];
  const texto = comAvisoDaTranscricao(
    `Análise com as duas IAs: ${partes.join('; ')}.`,
    avisos.join(' '),
  );
  if (!algumaDeuCerto(desfechos)) return { texto, tom: 'error' };
  return { texto, tom: avisos.length > 0 ? 'warning' : 'success' };
}

/** O que vai para a mutação da análise: uma IA, ou as duas (`asDuas`). */
export interface PedidoDeAnalise {
  usarDiarizacao: boolean;
  provider?: ProviderIA;
  asDuas?: boolean;
}

/** Alguma IA respondeu: só então o modal fecha. Com as duas falhando ele fica
 * aberto, para tentar de novo. */
export function algumaDeuCerto(desfechos: DesfechoDaAnalise[]): boolean {
  return desfechos.some((d) => d.ok);
}

/**
 * Qual botão gira, a partir das análises desta live em voo: o provedor pedido,
 * ou, na dupla, a IA da vez. Sem nada em voo, nenhum.
 */
export function quemAnalisa(
  pedidos: (PedidoDeAnalise | undefined)[],
  vez: ProviderIA | null,
): { provider: ProviderIA | null; asDuas: boolean } {
  if (pedidos.length === 0) return { provider: null, asDuas: false };
  const pedido = pedidos[pedidos.length - 1];
  if (pedido?.asDuas) return { provider: vez ?? 'claude', asDuas: true };
  return { provider: pedido?.provider ?? 'claude', asDuas: false };
}
