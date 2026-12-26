import { api, dados, type Schema } from '@/shared/api';

// RN-66 e RN-69: o vídeo que o operador monta com as passagens de um tema, e o que ele gera.

export type Montagem = Schema<'MontagemResponse'>;
export type ItemDaMontagem = Schema<'ItemDaMontagemResponse'>;
export type VideoDoTema = Schema<'VideoDoTemaResponse'>;
export type MontagemComecada = Schema<'MontagemComecadaResponse'>;
export type EscolhaDaMontagem = Schema<'EscolhaRequest'>;
export type PapelDaPassagem = Schema<'PapelDaPassagem'>;

const doTema = (temaId: string) => ({ params: { path: { tema_id: temaId } } });

export const montagensApi = {
  listar: () => dados(api.GET('/api/montagens')),
  ler: (temaId: string) => dados(api.GET('/api/montagens/{tema_id}', doTema(temaId))),
  gravar: (temaId: string, itens: EscolhaDaMontagem[]) =>
    dados(api.PUT('/api/montagens/{tema_id}', { ...doTema(temaId), body: { itens } })),
  gerarVideo: (temaId: string) => dados(api.POST('/api/montagens/{tema_id}/gerar', doTema(temaId))),
};
