import { API_BASE } from '@/lib/apiBase';
import { api, dados } from '@/shared/api';

// D-1159: a filmstrip da linha do tempo do editor (DIRECAO §7.3). O plano vem pelo
// cliente gerado; o sprite é uma imagem, e a tela monta o endereço dela para o CSS.

export const faixaDeQuadrosApi = {
  /** O plano da faixa; o backend extrai o sprite no primeiro pedido. */
  obter: (corteId: string) =>
    dados(api.GET('/api/cortes/{corte_id}/faixa-de-quadros', { params: { path: { corte_id: corteId } } })),
};

/** O sprite de uma versão: o endereço nunca muda de conteúdo, o navegador o guarda. */
export function imagemDaFaixaUrl(corteId: string, versao: string): string {
  return `${API_BASE}/cortes/${corteId}/faixa-de-quadros/${versao}.jpg`;
}
