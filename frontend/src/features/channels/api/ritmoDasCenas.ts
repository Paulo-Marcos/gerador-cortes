import { api, dados, type Schema } from '@/shared/api';
// D-1338: cliente HTTP do ritmo de leitura das cenas do canal ativo.

export type RitmoDasCenas = Schema<'RitmoDasCenas'>;
export type RitmoDasCenasPayload = Schema<'RitmoDasCenasRequest'>;

export const ritmoDasCenasApi = {
  ler: () => dados(api.GET('/api/channels/ativo/ritmo-das-cenas')),

  salvar: (ritmo: RitmoDasCenasPayload) =>
    dados(api.PUT('/api/channels/ativo/ritmo-das-cenas', { body: ritmo })),
};
