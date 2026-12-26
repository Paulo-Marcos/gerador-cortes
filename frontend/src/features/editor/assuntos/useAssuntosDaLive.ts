import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useToast } from '@/components/ui/toaster';
import { mensagemErro } from '@/lib/mensagemErro';
import { assuntosApi } from '../api/assuntos';
import { mapaACaminho } from './leituraDosAssuntos';

// O mapa sai no backend, sem gesto que avise a tela: só perguntando se descobre.
const POLL_MS = 3_000;

const assuntosKey = (projetoId: string) => ['projeto', projetoId, 'assuntos'] as const;

export function useAssuntosDaLive(projetoId: string) {
  return useQuery({
    queryKey: assuntosKey(projetoId),
    queryFn: () => assuntosApi.ler(projetoId),
    refetchInterval: (query) => (mapaACaminho(query.state.data) ? POLL_MS : false),
  });
}

export function useGerarAssuntos(projetoId: string) {
  const qc = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: () => assuntosApi.gerar(projetoId),
    onError: (erro) => notify(mensagemErro(erro, 'Não consegui pedir os assuntos.'), { tone: 'error' }),
    // Espera a releitura: sem ela o botão voltaria a valer antes do "Separando os assuntos…".
    onSettled: () => qc.invalidateQueries({ queryKey: assuntosKey(projetoId) }),
  });
}
