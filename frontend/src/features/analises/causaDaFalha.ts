import type { LlmCall } from '@/features/ia';

// Issue 578: as categorias que o backend grava em `llm_calls.erro_causa`
// (`infrastructure/causa_da_falha.py`), no vocabulário da tela.
const NOME: Record<string, string> = {
  timeout: 'tempo esgotado',
  codigo_de_saida: 'o CLI saiu com erro',
  erro_do_modelo: 'erro do modelo',
  limite_da_assinatura: 'limite da assinatura',
  sem_login: 'sem login',
  resposta_invalida: 'resposta inválida',
  configuracao: 'configuração',
  erro_do_servico: 'erro do serviço',
  inesperada: 'erro inesperado',
};

/** O nome curto da causa, para o selo. Causa nova ou falha antiga cai no que houver. */
export function nomeDaCausa(call: Pick<LlmCall, 'erro_causa' | 'erro_tipo'>): string {
  const causa = call.erro_causa ?? '';
  return NOME[causa] || causa || call.erro_tipo || 'erro';
}
