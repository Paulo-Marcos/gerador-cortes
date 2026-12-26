import type { StatusExportCorte } from '@/types/models';
import type { Primario } from './acoesDaLinha';
import type { SeloDoCorte } from './leituraDoMapa';

// RN-67: o envio do corte parou no meio (o app fechou, a conexão caiu), e o YouTube pode ter o
// vídeo. A linha deixa de oferecer o envio até o operador conferir no canal.

export const AVISO_DO_INTERROMPIDO = 'envio interrompido, confira no YouTube antes de repetir';

/** O envio parou no meio? Se sim, o selo da linha diz isso no lugar do estado do corte. */
export function lerInterrupcao(status: StatusExportCorte, selo: SeloDoCorte) {
  const interrompido = Boolean(status.youtube_envio_interrompido);
  return { interrompido, selo: interrompido ? ({ tom: 'convite', texto: 'Interrompido' } as const) : selo };
}

/** O gesto de quem achou o vídeo no canal. Quem não achou libera a publicação, pelo "⋯". */
export const primarioDoInterrompido = (informarUrl: () => void): Primario => ({
  texto: 'Informar a URL',
  icone: 'link',
  forte: true,
  acao: informarUrl,
});
