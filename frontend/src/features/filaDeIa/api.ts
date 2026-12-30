import { api, dados, type Schema } from '@/shared/api';

// Issue 578 (RN-52): os providers de IA suspensos por falhas seguidas, e o "Retomar".

export type SuspensaoDaIa = Schema<'SuspensaoResponse'>;

export const filaDeIaApi = {
  suspensoes: () => dados(api.GET('/api/fila-de-ia/suspensoes')),
  retomar: (provider: SuspensaoDaIa['provider']) =>
    dados(api.POST('/api/fila-de-ia/{provider}/retomar', { params: { path: { provider } } })),
  /** RN-90: o que a outra IA fez no lugar da escolhida. */
  trocas: () => dados(api.GET('/api/fila-de-ia/trocas')),
  dispensarTrocas: () => dados(api.DELETE('/api/fila-de-ia/trocas')),
};
