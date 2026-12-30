// D-564/D-908: o cliente HTTP do lote de publicação e da agenda que o distribui.
// Saiu de `shortsApi` quando ele chegou ao teto de tamanho (D-771).
import { api, dados, type Schema } from '@/shared/api';
import { comEscolhaDeCapa } from './semCapa';
import type { EnvioAssistido } from './shortsApi';

/** Um item do lote e a data que a janela do canal propôs para ele. */
export type LinhaDaAgenda = Schema<'LinhaDaAgenda'>;
/** RN-84: como está a fila de uma rede, com a frase pronta. */
export type FilaDoDestino = Schema<'FilaDoDestino'>;
/** RN-54: um envio que parou antes de "publicado", com a idade dele. */
export type PendenciaDePublicacao = Schema<'PendenciaDePublicacao'>;
export type PendenciasDaFila = Schema<'PendenciasResponse'>;
export type AgendaParaEnvio = Schema<'ItemDaAgendaRequest'>[];

/** O que a tela escolhe antes de disparar o lote. */
export interface OpcoesDoLote extends EnvioAssistido {
  tiktokAssistido: boolean;
  instagramAssistido: boolean;
  republicar: boolean;
  /** D-908: uma data por item; quando vem, `agendarPara` é ignorado. */
  agenda?: AgendaParaEnvio;
}

export const loteApi = {
  /**
   * Dispara o lote. `alvos` vão prefixados por tipo ("short:uuid"), porque o
   * mesmo lote mistura o vertical do short e o 16:9 do corte.
   */
  criar: (alvos: string[], plataformas: string[], opcoes: OpcoesDoLote) =>
    dados(
      api.POST('/api/shorts/lote', {
        body: comEscolhaDeCapa({
          alvos,
          plataformas,
          tiktok_assistido: opcoes.tiktokAssistido,
          instagram_assistido: opcoes.instagramAssistido,
          publicar_sozinho: opcoes.publicarSozinho,
          agendar_para: opcoes.agendarPara,
          republicar: opcoes.republicar,
          agenda: opcoes.agenda ?? [],
        }, opcoes.semCapa),
      }),
    ),

  /** RN-84: a situação de cada fila, contando os `entrando` itens ainda não agendados. */
  verFilas: (plataformas: string[], entrando: number) =>
    dados(api.GET('/api/shorts/lote/filas', { params: { query: { plataformas, entrando } } })),

  /** D-908: a data de cada item ANTES do clique, pela janela do canal. */
  preverAgenda: (alvos: string[], plataformas: string[]) =>
    dados(api.POST('/api/shorts/lote/agenda', { body: { alvos, plataformas } })),

  /** RN-84: a mesma agenda e, no mesmo pedido, como fica a fila de cada rede. */
  preverAgendaComFilas: (alvos: string[], plataformas: string[]) =>
    dados(api.POST('/api/shorts/lote/agenda', { body: { alvos, plataformas, com_filas: true } })),

  // ─── RN-54: as pendências; os dois gestos devolvem a lista já mudada ─────

  verPendencias: () => dados(api.GET('/api/shorts/lote/pendencias')),

  dispensarPendencia: (id: string) =>
    dados(
      api.POST('/api/shorts/lote/pendencias/{pendencia_id}/dispensar', {
        params: { path: { pendencia_id: id } },
      }),
    ),

  retomarPendencia: (id: string) =>
    dados(
      api.POST('/api/shorts/lote/pendencias/{pendencia_id}/retomar', {
        params: { path: { pendencia_id: id } },
      }),
    ),
};
