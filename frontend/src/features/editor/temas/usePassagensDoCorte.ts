import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useToast } from '@/components/ui/toaster';
import { mensagemErro } from '@/lib/mensagemErro';
import { temasApi, type GuardarPassagemRequest } from '../api/temas';

/** A raiz de tudo o que é tema: a página dos temas lê e invalida pela mesma. */
export const TEMAS_KEY = ['temas'] as const;
/** Sob a mesma raiz: a passagem é da live, então guardar aqui muda também a lista do vizinho. */
const passagensKey = (corteId: string) => [...TEMAS_KEY, 'passagens-do-corte', corteId] as const;

export function useTemas() {
  return useQuery({
    queryKey: [...TEMAS_KEY, 'lista'],
    queryFn: temasApi.listarTemas,
    select: (resposta) => resposta.temas,
  });
}

export function usePassagensDoCorte(corteId: string) {
  return useQuery({
    queryKey: passagensKey(corteId),
    queryFn: () => temasApi.listarPassagens(corteId),
    select: (resposta) => resposta.passagens,
  });
}

export function useGuardarPassagem(corteId: string) {
  const qc = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (body: GuardarPassagemRequest) => temasApi.guardarPassagem(corteId, body),
    // Sem toast no sucesso: ele cairia em cima da lista e do desfazer. O painel confirma.
    onSuccess: () => void qc.invalidateQueries({ queryKey: TEMAS_KEY }),
    onError: (erro) =>
      notify(mensagemErro(erro, 'Não foi possível guardar para o tema.'), { tone: 'error' }),
  });
}

export function useDesfazerPassagem() {
  const qc = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: temasApi.desfazerPassagem,
    onError: (erro) =>
      notify(mensagemErro(erro, 'Não foi possível tirar do tema.'), { tone: 'error' }),
    // Também na falha: a que já não existia precisa sair da lista.
    onSettled: () => qc.invalidateQueries({ queryKey: TEMAS_KEY }),
  });
}
