import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { Icon } from '@/upgrade/Icon';
import { filaDeIaApi } from './api';

// RN-90: a troca acontece no que roda sozinho, muitas vezes com o operador noutra tela ou
// longe do computador. Por isso o aviso fica até o "Entendi", em vez de passar como toast.

export const TROCAS_KEY = ['fila-de-ia', 'trocas'] as const;

const POLL_MS = 15_000;

export function AvisoIaTrocada() {
  const cliente = useQueryClient();
  const { data } = useQuery({
    queryKey: TROCAS_KEY,
    queryFn: filaDeIaApi.trocas,
    refetchInterval: POLL_MS,
    retry: false,
  });
  const dispensar = useMutation({
    mutationFn: filaDeIaApi.dispensarTrocas,
    onSuccess: (estado) => cliente.setQueryData(TROCAS_KEY, estado),
  });
  const avisos = data?.avisos ?? [];
  if (!avisos.length) return null;
  return (
    <div
      role="status"
      className="flex flex-none flex-wrap items-center gap-x-3 gap-y-1 border-b border-fio bg-painel-solido px-4 py-1.5 text-pequeno text-fg-2"
    >
      <Icon name="info" className="flex-none" />
      <span className="min-w-0 flex-1 [overflow-wrap:anywhere]">{avisos.join(' ')}</span>
      <Button
        variant="secundario"
        size="pq"
        onClick={() => dispensar.mutate()}
        carregando={dispensar.isPending}
      >
        Entendi
      </Button>
    </div>
  );
}
