import type { ProviderIA } from '@/lib/providerIa';
import { api, dados, type Schema } from '@/shared/api';
// D-447: cliente HTTP da avaliação automática da ESTRUTURA do bruto — a nota que
// a IA dá depois de ler o que sobrou com as emendas marcadas. Endpoints em
// routers/avaliacao_bruto.py.
// D-722: pelo cliente gerado; o veredito e a gravidade vêm do domínio.

export type TipoApontamento = Schema<'TipoApontamentoResponse'>;
type DoContrato = Schema<'AvaliacaoBrutoResponse'>;
type ApontamentoDoContrato = DoContrato['apontamentos'][number];
type SoNaUltimaNota = 'do_bruto_atual' | 'video_na_pos' | 'mesmos_trechos' | 'aberta';
/** Do motivo, o que é fixo é o que o avaliador escreveu; o ponto dele pode faltar (RN-80). */
type DoAvaliador = 'tipo' | 'rotulo' | 'gravidade' | 'momento' | 'descricao';
export type ApontamentoBruto = Pick<ApontamentoDoContrato, DoAvaliador> &
  Partial<Omit<ApontamentoDoContrato, DoAvaliador>>;
/** `do_bruto_atual` só vem na última nota do corte: `false` = a do bruto em disco ainda vem. */
export type AvaliacaoBruto = Omit<DoContrato, 'apontamentos' | SoNaUltimaNota> &
  Partial<Pick<DoContrato, SoNaUltimaNota>> & { apontamentos: ApontamentoBruto[] };
export type VereditoBruto = AvaliacaoBruto['veredito'];
export type GravidadeApontamento = ApontamentoBruto['gravidade'];
/** RN-92: a IA acertou neste motivo? */
export type Julgamento = NonNullable<ApontamentoBruto['julgamento']>;

const doCorte = (corteId: string) => ({ params: { path: { corte_id: corteId } } });

export const avaliacaoBrutoApi = {
  tipos: () => dados(api.GET('/api/avaliacao-bruto/tipos')).then((r) => r.tipos),

  /** Última avaliação do corte; `null` = nunca avaliado. */
  obter: (corteId: string) =>
    dados(api.GET('/api/avaliacao-bruto/corte/{corte_id}', doCorte(corteId))).then((r) => r.avaliacao),

  /** A série completa do corte, da mais recente para a mais antiga. */
  historico: (corteId: string) =>
    dados(api.GET('/api/avaliacao-bruto/corte/{corte_id}/historico', doCorte(corteId))).then(
      (r) => r.avaliacoes,
    ),

  /** A última avaliação de cada corte da live. */
  doProjeto: (projetoId: string) =>
    dados(
      api.GET('/api/avaliacao-bruto/projeto/{projeto_id}', { params: { path: { projeto_id: projetoId } } }),
    ).then((r) => r.avaliacoes),

  /** O operador viu os motivos desta nota (RN-92). */
  registrarAbertura: (avaliacaoId: string) =>
    dados(
      api.POST('/api/avaliacao-bruto/nota/{avaliacao_id}/abertura', {
        params: { path: { avaliacao_id: avaliacaoId } },
      }),
    ).then((r) => r.avaliacao),

  /** A marca do operador num motivo; `null` a desfaz (RN-92). */
  julgar: (avaliacaoId: string, indice: number, julgamento: Julgamento | null) =>
    dados(
      api.PUT('/api/avaliacao-bruto/nota/{avaliacao_id}/motivo/{indice}', {
        params: { path: { avaliacao_id: avaliacaoId, indice } },
        body: { julgamento },
      }),
    ).then((r) => r.avaliacao),

  /** Reavalia o bruto atual sem regerar o vídeo (o normal é rodar sozinha). */
  reavaliar: (corteId: string, provider?: ProviderIA) =>
    dados(
      api.POST('/api/avaliacao-bruto/corte/{corte_id}', {
        params: { path: { corte_id: corteId }, query: { provider } },
      }),
    ).then((r) => r.avaliacao),
};
