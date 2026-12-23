// D-1338: seção "Tempo de leitura das cenas" na tela de Canais. Container: lê e grava o
// ritmo do canal ativo e entrega ao formulário burro. Cada canal tem o seu nível de
// retenção, então o ritmo é do canal, como pede o ADR-0012.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { useToast } from '@/components/ui/toaster';
import { ritmoDasCenasApi } from '@/features/channels/api/ritmoDasCenas';
import { mensagemErro } from '@/lib/mensagemErro';
import { RitmoDasCenasForm } from './RitmoDasCenasForm';

const CHAVE_RITMO_DAS_CENAS = ['ritmo-das-cenas'] as const;

export function RitmoDasCenasSection() {
  const queryClient = useQueryClient();
  const { notify } = useToast();
  const query = useQuery({ queryKey: CHAVE_RITMO_DAS_CENAS, queryFn: ritmoDasCenasApi.ler });
  const salvar = useMutation({
    mutationFn: ritmoDasCenasApi.salvar,
    onSuccess: (gravado) => {
      queryClient.setQueryData(CHAVE_RITMO_DAS_CENAS, gravado);
      notify('Tempo de leitura das cenas atualizado.', { tone: 'success' });
    },
  });

  return (
    <section className="grid gap-3 rounded-campo border border-fio bg-painel-solido p-5">
      <h2 className="text-lg font-semibold text-fg">Tempo de leitura das cenas</h2>
      <p className="text-sm text-fg-2">
        Quanto tempo o texto fica em tela neste canal. Ritmo menor segura mais a cena; ritmo maior
        deixa o vídeo mais rápido. Vale para as próximas cenas geradas: as que já existem só mudam
        se você gerar de novo.
      </p>
      {query.isError && (
        <EstadoDeErro
          className="p-5"
          titulo="Não consegui carregar o tempo de leitura"
          motivo={mensagemErro(query.error, 'O backend não respondeu. Tente de novo.')}
          aoTentar={() => void query.refetch()}
        />
      )}
      {query.data && (
        <RitmoDasCenasForm
          ritmo={query.data}
          pending={salvar.isPending}
          erroDoServidor={
            salvar.isError ? mensagemErro(salvar.error, 'Erro ao salvar o tempo de leitura.') : null
          }
          onSave={(ritmo) => salvar.mutate(ritmo)}
        />
      )}
    </section>
  );
}
