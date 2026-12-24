import { api, dados, type Schema } from '@/shared/api';

// Filtros de cinema do render. D-722: saiu de lib/api.ts para a feature, sobre o
// cliente gerado. A revisão final e as configurações também listam os filtros, e
// importam daqui.

export type FiltroExport = Schema<'FiltroExport'>;

export const filtrosApi = {
  listarFiltros: () => dados(api.GET('/api/export/filtros')),
};
