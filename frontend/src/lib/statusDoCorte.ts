import type { Corte, StatusCorte } from '@/types/models';

// Um corte `processado` (bruto gerado ou render final) continua aprovado: só
// passou da etapa. A regra estava escrita em três lugares, e uma cópia que esquecia o
// `processado` fez o principal do editor dizer "Aprovar corte" num corte
// processado — e o clique o devolver a proposto (D-864).
const APROVADOS = new Set<StatusCorte>(['aprovado', 'processado']);

/** O corte está aprovado — inclusive se já foi processado. */
export function estaAprovado(status: StatusCorte): boolean {
  return APROVADOS.has(status);
}

/**
 * A palavra do corte nos mapas do Editor e da Biblioteca (D-1213): "pronto" só com render
 * final; o resto dos aprovados é "aprovado". `processado` não prova render, porque o export
 * o marca já ao gerar o bruto (RN-04). A luz não sai daqui: todo aprovado acende (D-1150).
 */
export function lerEstadoNoMapa(
  corte: Pick<Corte, 'status' | 'is_pos_producao'>,
): 'proposto' | 'aprovado' | 'pronto' | 'riscado' {
  if (corte.status === 'rejeitado') return 'riscado';
  if (!estaAprovado(corte.status)) return 'proposto';
  return corte.is_pos_producao === 1 ? 'pronto' : 'aprovado';
}

/** O veredito alterna: aprovado (ou processado) volta a proposto; o resto é aprovado. */
export function statusAoAlternarVeredito(status: StatusCorte): StatusCorte {
  return estaAprovado(status) ? 'proposto' : 'aprovado';
}
