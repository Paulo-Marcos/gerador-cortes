import { api, dados, type Schema } from '@/shared/api';

// RN-75: os assuntos em que a IA separou a live. Um mapa por live, e não por corte.

export type AssuntoDaLive = Schema<'AssuntoResponse'>;
export type MapaDeAssuntos = Schema<'MapaDeAssuntosResponse'>;

const daLive = (projetoId: string) => ({ params: { path: { projeto_id: projetoId } } });

export const assuntosApi = {
  ler: (projetoId: string) => dados(api.GET('/api/projetos/{projeto_id}/assuntos', daLive(projetoId))),
  gerar: (projetoId: string) => dados(api.POST('/api/projetos/{projeto_id}/assuntos', daLive(projetoId))),
};
