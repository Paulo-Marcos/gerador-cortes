import { api, dados, type Schema } from '@/shared/api';

// RN-60: os temas do canal e as passagens da live guardadas para eles.

export type PassagemGuardada = Schema<'PassagemResponse'>;
export type PassagemComOrigem = Schema<'PassagemComOrigemResponse'>;
export type GuardarPassagemRequest = Schema<'GuardarPassagemRequest'>;

const doCorte = (corteId: string) => ({ params: { path: { corte_id: corteId } } });

export const temasApi = {
  listarTemas: () => dados(api.GET('/api/temas')),

  listarPassagens: (corteId: string) =>
    dados(api.GET('/api/temas/passagens-do-corte/{corte_id}', doCorte(corteId))),

  guardarPassagem: (corteId: string, body: GuardarPassagemRequest) =>
    dados(api.POST('/api/temas/passagens-do-corte/{corte_id}', { ...doCorte(corteId), body })),

  listarGuardadas: () => dados(api.GET('/api/temas/passagens')),

  anotarPassagem: (passagemId: string, anotacao: string) =>
    dados(
      api.PUT('/api/temas/passagens/{passagem_id}/anotacao', {
        params: { path: { passagem_id: passagemId } },
        body: { anotacao },
      }),
    ),

  desfazerPassagem: (passagemId: string) =>
    dados(
      api.DELETE('/api/temas/passagens/{passagem_id}', {
        params: { path: { passagem_id: passagemId } },
      }),
    ),
};
