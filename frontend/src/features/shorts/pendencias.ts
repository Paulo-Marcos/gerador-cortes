// RN-54: o que a tela diz de uma publicação que parou no meio. O prazo e o vencimento
// são do backend; aqui só se escolhem as palavras.
import type { TomDoSelo } from '@/components/ui/selo';
import type { PendenciaDePublicacao, PendenciasDaFila } from './loteApi';
import type { LotePublicacao } from './shortsApi';

const MS_POR_DIA = 24 * 60 * 60 * 1000;

/** Dias completos desde um instante do backend, que manda UTC sem o fuso escrito. */
export function diasDesde(utcSemFuso: string, agora: number = Date.now()): number {
  const instante = Date.parse(`${utcSemFuso}Z`);
  return Number.isNaN(instante) ? 0 : Math.max(0, Math.floor((agora - instante) / MS_POR_DIA));
}

export function textoDaIdade(dias: number): string {
  if (dias === 0) return 'hoje';
  return dias === 1 ? 'há 1 dia' : `há ${dias} dias`;
}

interface FalaDaPendencia {
  tom: TomDoSelo;
  selo: string;
  /** O que "está no ar" quer dizer neste estado. */
  publiquei: string;
  /** O que fazer agora; vazio quando o detalhe do envio já diz. */
  recado: string;
}

const FALAS: Partial<Record<PendenciaDePublicacao['estado'], FalaDaPendencia>> = {
  sua_vez: { tom: 'convite', selo: 'sua vez', publiquei: 'Publiquei', recado: '' },
  conferir: { tom: 'convite', selo: 'conferir', publiquei: 'Saiu no ar', recado: '' },
  aguardando: {
    tom: 'inerte',
    selo: 'não enviado',
    publiquei: 'Publiquei',
    recado: 'O lote parou antes de chegar neste vídeo. Publique de novo, ou dispense.',
  },
  preparando: {
    tom: 'inerte',
    selo: 'interrompido',
    publiquei: 'Publiquei',
    recado: 'O envio parou no meio. Confira no perfil antes de publicar de novo.',
  },
};

export function falaDaPendencia(pendencia: PendenciaDePublicacao): FalaDaPendencia {
  return FALAS[pendencia.estado] ?? { tom: 'inerte', selo: pendencia.estado, publiquei: 'Publiquei', recado: '' };
}

/** A dica do "Dispensar". No envio que pode ter saído, ela diz que dispensar libera a repetição (RN-67). */
export function dicaDoDispensar(estado: PendenciaDePublicacao['estado']): string {
  return estado === 'conferir' || estado === 'preparando'
    ? 'Só se o vídeo não saiu no perfil: tira da fila e deixa enviar de novo'
    : 'Tirar da fila. Não apaga nem cancela o post; dá para retomar';
}

/**
 * O lote terminado que já tem item fora da fila sai do cartão: os itens dele passam a
 * aparecer um a um na lista de pendências, que separa o vivo do vencido.
 */
export function loteSaiuDaFila(lote: LotePublicacao, pendencias: PendenciasDaFila | undefined): boolean {
  return lote.terminou && Boolean(pendencias?.fora.some((p) => p.lote_id === lote.lote_id));
}

/**
 * As pendências vivas que o cartão do lote ainda não mostra: nenhuma aparece duas vezes. A
 * exceção é o "conferir" do lote que terminou: o cartão só diz "saiu no ar", e quem não achou o
 * vídeo no perfil precisa do Dispensar, que mora na lista (RN-67).
 */
export function vivasForaDoCartao(
  pendencias: PendenciasDaFila | undefined,
  loteNoCartao: LotePublicacao | null,
): PendenciaDePublicacao[] {
  return (pendencias?.vivas ?? []).filter(
    (p) => p.lote_id !== loteNoCartao?.lote_id || (loteNoCartao.terminou && p.estado === 'conferir'),
  );
}
