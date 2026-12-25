import { api, dados, type Schema } from '@/shared/api';

// RN-61: a análise automática da live (Claude, Gemini e trechos) roda no backend. A tela
// só pergunta em que passo ela está e pede de novo o que faltou.

export type SituacaoDaCadeia = Schema<'SituacaoDaCadeiaResponse'>;
export type EtapaDaCadeia = Schema<'EtapaDaCadeiaResponse'>;

const daLive = (projetoId: string) => ({ params: { path: { projeto_id: projetoId } } });

export const cadeiaApi = {
  situacao: (projetoId: string) =>
    dados(api.GET('/api/projetos/{projeto_id}/cadeia', daLive(projetoId))),
  pedir: (projetoId: string, usarDiarizacao: boolean) =>
    dados(
      api.POST('/api/projetos/{projeto_id}/cadeia', {
        params: { path: { projeto_id: projetoId }, query: { usar_diarizacao: usarDiarizacao } },
      }),
    ),
  repetir: (projetoId: string) =>
    dados(api.POST('/api/projetos/{projeto_id}/cadeia/repetir', daLive(projetoId))),
};
