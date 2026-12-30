import { api, dados } from '@/shared/api';

// RN-64: o que a medida automática achou neste corte. As partes ajustadas à mão viajam
// no próprio corte (`sincronia_por_parte`).
export const sincroniaPorParteApi = {
  obter: (corteId: string) =>
    dados(api.GET('/api/sincronia-por-parte/{corte_id}', { params: { path: { corte_id: corteId } } })),
  /** RN-56: a correção automática que o bruto trouxe; `null` quando não há o que dizer. */
  conferencia: (corteId: string) =>
    dados(api.GET('/api/sincronia-por-parte/{corte_id}/conferencia', { params: { path: { corte_id: corteId } } })),
  marcarComoVista: (corteId: string) =>
    dados(api.POST('/api/sincronia-por-parte/{corte_id}/conferencia/visto', { params: { path: { corte_id: corteId } } })),
};
