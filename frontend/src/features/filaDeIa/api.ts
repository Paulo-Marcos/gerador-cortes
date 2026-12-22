import { api, dados, type Schema } from '@/shared/api';

// Issue 578 (RN-52): os providers de IA suspensos por falhas seguidas, e o "Retomar".

export type SuspensaoDaIa = Schema<'SuspensaoResponse'>;

export const filaDeIaApi = {
  suspensoes: () => dados(api.GET('/api/fila-de-ia/suspensoes')),
  retomar: (provider: SuspensaoDaIa['provider']) =>
    dados(api.POST('/api/fila-de-ia/{provider}/retomar', { params: { path: { provider } } })),
};
