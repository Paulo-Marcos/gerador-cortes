import { useQuery } from '@tanstack/react-query';
import { analisesApi, type ErrosDoRobo } from './api';

/** Os erros do robô no TikTok e no Instagram: a contagem por semana e os recentes (RN-55). */
export function useErrosDoRobo() {
  return useQuery<ErrosDoRobo>({
    queryKey: ['analises', 'erros-do-robo'],
    queryFn: () => analisesApi.errosDoRobo(),
    staleTime: 15_000,
  });
}
