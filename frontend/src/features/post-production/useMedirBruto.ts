import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useToast } from '@/components/ui/toaster';
import { sincroniaPorParteApi } from '@/features/editor/api/sincroniaPorParte';
import { mensagemErro } from '@/lib/mensagemErro';

/** De quanto em quanto se pergunta se a medição do bruto acabou. */
const MEDINDO_MS = 5_000;
export const esperarAMedicao = (situacao?: string) => (situacao === 'conferindo' ? MEDINDO_MS : false);

export const chaveDaCorrecao = (corteId: string) => ['correcao-do-bruto', corteId] as const;
export const chaveDoParecer = (corteId: string) => ['parecer-da-sincronia', corteId] as const;

/** RN-56: mede a boca e a voz neste bruto, em segundo plano. */
export function useMedirBruto(corteId: string) {
  const cliente = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: () => sincroniaPorParteApi.medirBruto(corteId),
    // As duas linhas leem o mesmo bruto: a do que o app corrigiu e a do parecer.
    onSuccess: () =>
      Promise.all([chaveDaCorrecao(corteId), chaveDoParecer(corteId)].map((queryKey) => cliente.invalidateQueries({ queryKey }))),
    onError: (erro) => notify(`Não consegui medir o bruto: ${mensagemErro(erro, 'erro desconhecido.')}`, { tone: 'error' }),
  });
}
