import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useToast } from '@/components/ui/toaster';
import { temasApi } from '@/features/editor/api/temas';
import { TEMAS_KEY } from '@/features/editor/temas/usePassagensDoCorte';
import { mensagemErro } from '@/lib/mensagemErro';

export function usePassagensGuardadas() {
  return useQuery({
    queryKey: [...TEMAS_KEY, 'passagens'],
    queryFn: temasApi.listarGuardadas,
    select: (resposta) => resposta.passagens,
  });
}

export function useAnotarPassagem() {
  const qc = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: ({ id, anotacao }: { id: string; anotacao: string }) => temasApi.anotarPassagem(id, anotacao),
    // Espera a lista nova: sem isso, a anotação antiga reaparece por um instante ao fechar o campo.
    onSuccess: () => qc.invalidateQueries({ queryKey: TEMAS_KEY }),
    onError: (erro) =>
      notify(mensagemErro(erro, 'Não foi possível salvar a anotação.'), { tone: 'error' }),
  });
}
