import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { analisesApi, type FrenteAoCanal, type TipoDeVideo } from './api';

export const VIDEOS_POR_PAGINA = 20;

/** Uma página da lista "Cada vídeo frente ao canal" (RN-68). */
export function useFrenteAoCanal(tipo: TipoDeVideo, pagina: number) {
  return useQuery<FrenteAoCanal>({
    queryKey: ['analises', 'frente-ao-canal', tipo, pagina],
    queryFn: () => analisesApi.frenteAoCanal(tipo, pagina * VIDEOS_POR_PAGINA, VIDEOS_POR_PAGINA),
    staleTime: 30_000,
    placeholderData: keepPreviousData,
  });
}
