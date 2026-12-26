import { useQuery } from '@tanstack/react-query';
import { analisesApi, type CurvaDeRetencao, type FrenteAoCanal, type TipoDeVideo } from './api';

export const VIDEOS_POR_PAGINA = 20;

export const FRENTE_AO_CANAL_KEY = ['analises', 'frente-ao-canal'];

/** Uma página da lista "Cada vídeo frente ao canal" (RN-68). */
export function useFrenteAoCanal(tipo: TipoDeVideo, pagina: number) {
  return useQuery<FrenteAoCanal>({
    queryKey: [...FRENTE_AO_CANAL_KEY, tipo, pagina],
    queryFn: () => analisesApi.frenteAoCanal(tipo, pagina * VIDEOS_POR_PAGINA, VIDEOS_POR_PAGINA),
    staleTime: 30_000,
    // Só entre páginas: na troca de tipo, a lista anterior apareceria sob o nome do novo.
    placeholderData: (anterior, consulta) => (consulta?.queryKey[2] === tipo ? anterior : undefined),
  });
}

/** A curva de um vídeo (RN-70); sob a chave da lista, para a sincronização refazer as duas. */
export function useCurvaDeRetencao(videoId: string) {
  return useQuery<CurvaDeRetencao>({
    queryKey: [...FRENTE_AO_CANAL_KEY, 'curva', videoId],
    queryFn: () => analisesApi.curvaDeRetencao(videoId),
    staleTime: 30_000,
  });
}
