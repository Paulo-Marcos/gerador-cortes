import { API_BASE } from '@/lib/apiBase';
import { api, dados, type Schema } from '@/shared/api';

// E-022: a Área de Análises — telemetria proposta×final (D-303) e desempenho no
// YouTube (D-305). D-722: saiu de lib/api.ts para a feature, sobre o cliente
// gerado; os tipos são os do contrato, que o backend passou a declarar.

export type TelemetriaProjeto = Schema<'TelemetriaProjetoResponse'>;
export type TelemetriaCorteDiff = TelemetriaProjeto['cortes'][number];
/** Situação do corte na telemetria (domain/corte/telemetria_cortes.py). */
export type TelemetriaSituacao = TelemetriaCorteDiff['situacao'];
export type YoutubeStatsStatus = Schema<'YoutubeStatsStatusResponse'>;
export type YoutubeVideoStat = YoutubeStatsStatus['videos'][number];
export type LevantamentoDuracao = Schema<'LevantamentoDuracao'>;
export type LevantamentoTitulo = Schema<'LevantamentoTitulo'>;
/** `iniciado` = sync disparada; `erro` + `precisa_reautorizar` = falta escopo OAuth. */
export type YoutubeStatsSyncResult = Schema<'YoutubeStatsSyncResponse'>;
/** RN-55: os erros do robô de publicação, por semana e um a um. */
export type ErrosDoRobo = Schema<'ErrosDoRoboResponse'>;
export type SemanaDeErros = Schema<'SemanaDeErros'>;
export type ErroDoRobo = Schema<'ErroDoRobo'>;
export type CategoriaDoErro = Schema<'CategoriaDoErro'>;
/** RN-68: cada vídeo do canal frente à mediana dos anteriores parecidos. */
export type FrenteAoCanal = Schema<'FrenteAoCanalResponse'>;
export type VideoFrenteAoCanal = Schema<'VideoFrenteAoCanal'>;
export type ComparacaoComOCanal = Schema<'ComparacaoComOCanal'>;
export type TipoDeVideo = Schema<'TipoDeVideo'>;
/** RN-70: quanto do público seguia assistindo em cada ponto do vídeo. */
export type CurvaDeRetencao = Schema<'CurvaDeRetencaoResponse'>;
export type LeituraDaCurva = Schema<'LeituraDaCurva'>;
export type CurvaNormalDoCanal = Schema<'CurvaNormalDoCanal'>;
export type AberturaDoVideo = Schema<'AberturaDoVideo'>;
export type MarcaDaCurva = Schema<'MarcaDaCurva'>;
/** RN-92: quanto cada IA acerta nos motivos da nota do bruto. */
export type AcertoPorIa = Schema<'AcertoPorIaResponse'>;
export type AcertoDaIa = Schema<'AcertoDaIa'>;

export const analisesApi = {
  obterTelemetriaCortes: (projetoId: string) =>
    dados(
      api.GET('/api/projetos/{projeto_id}/telemetria-cortes', {
        params: { path: { projeto_id: projetoId } },
      }),
    ),

  /** O CSV é baixado pelo navegador, então é uma URL e não uma chamada. */
  telemetriaCortesCsvUrl: () => `${API_BASE}/projetos/telemetria-cortes/export?formato=csv`,

  obterYoutubeStatsStatus: () => dados(api.GET('/api/projetos/youtube-stats/status')),

  levantamentoDuracaoRetencao: () =>
    dados(api.GET('/api/projetos/youtube-stats/levantamento/duracao-retencao')),

  levantamentoTituloDesempenho: () =>
    dados(api.GET('/api/projetos/youtube-stats/levantamento/titulo-desempenho')),

  frenteAoCanal: (tipo: TipoDeVideo, pular: number, limite: number) =>
    dados(api.GET('/api/frente-ao-canal', { params: { query: { tipo, pular, limite } } })),

  curvaDeRetencao: (videoId: string) =>
    dados(api.GET('/api/frente-ao-canal/{video_id}/curva', { params: { path: { video_id: videoId } } })),

  acertoPorIa: () => dados(api.GET('/api/avaliacao-bruto/acerto')),

  errosDoRobo: () => dados(api.GET('/api/shorts/lote/erros')),

  sincronizarYoutubeStats: () => dados(api.POST('/api/projetos/youtube-stats/sync')),
};
