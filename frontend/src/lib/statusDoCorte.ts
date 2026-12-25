import type { Corte, StatusCorte, StatusExportCorte } from '@/types/models';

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
 * A palavra do corte nos mapas do Editor e da Biblioteca (D-1213): "pronto" é do corte
 * publicado, como em Cortes da live, ou com o vídeo final no disco; o resto dos aprovados é
 * "aprovado". Sem a publicação, a limpeza faria o corte no ar voltar a "aprovado" (D-1223).
 * `processado` não prova render, porque o export o marca já ao gerar o bruto (RN-04). A luz
 * não sai daqui: todo aprovado acende (D-1150), e todo "pronto" também.
 */
export function lerEstadoNoMapa(
  corte: Pick<Corte, 'status' | 'is_pos_producao' | 'youtube_url_publicado'>,
): 'proposto' | 'aprovado' | 'pronto' | 'riscado' {
  if (corte.youtube_url_publicado) return 'pronto';
  if (corte.status === 'rejeitado') return 'riscado';
  if (!estaAprovado(corte.status)) return 'proposto';
  return corte.is_pos_producao === 1 ? 'pronto' : 'aprovado';
}

type Envio = Pick<StatusExportCorte, 'youtube_url_publicado'> &
  Partial<Pick<StatusExportCorte, 'youtube_scheduled_at'>>;

/** Sem fuso, a hora é UTC, como o YouTube a devolve. */
const COM_FUSO = /(Z|[+-]\d{2}:?\d{2})$/i;

/**
 * O corte está no YouTube com data marcada que ainda não chegou: subiu, mas ninguém o vê.
 * O envio agendado grava a URL e a data juntas, então só a URL não prova que está no ar. A
 * mesma regra do backend (`ja_esta_no_ar`): data ilegível conta como no ar.
 */
export function estaAgendado(envio: Envio, agora = Date.now()): boolean {
  const data = envio.youtube_scheduled_at;
  if (!envio.youtube_url_publicado || !data) return false;
  return Date.parse(COM_FUSO.test(data) ? data : `${data}Z`) > agora;
}

/** O corte pode ser visto no YouTube agora. */
export function estaNoAr(envio: Envio, agora = Date.now()): boolean {
  return Boolean(envio.youtube_url_publicado) && !estaAgendado(envio, agora);
}

/**
 * O "pronto" das contagens da live (mapa, coluna dos cortes e etapa Revisão): tem vídeo, título
 * e capa, ou já subiu. Na live limpa o vídeo foi apagado, e só o título e a capa respondem.
 */
export function passouPelaRevisao(
  envio: Pick<StatusExportCorte, 'pronto_publicar' | 'titulo_youtube' | 'thumbnail_pronta' | 'youtube_url_publicado'>,
  arquivosLimpos: boolean,
): boolean {
  if (envio.youtube_url_publicado) return true;
  return arquivosLimpos ? Boolean(envio.titulo_youtube) && envio.thumbnail_pronta : envio.pronto_publicar;
}

/** O veredito alterna: aprovado (ou processado) volta a proposto; o resto é aprovado. */
export function statusAoAlternarVeredito(status: StatusCorte): StatusCorte {
  return estaAprovado(status) ? 'proposto' : 'aprovado';
}
