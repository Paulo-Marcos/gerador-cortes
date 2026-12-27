// RN-84: quantos na fila de cada rede, até que dia, e se o ritmo subiu.
//
// A frase vem pronta do backend, da mesma conta que escolhe as datas: a tela só
// mostra. Aumento de ritmo nunca é silencioso, então ela aparece onde se agenda
// (os lotes e o envio de um vídeo só) e em Horários de publicação.
import { useQuery } from '@tanstack/react-query';
import { Icon } from '@/upgrade/Icon';
import { loteApi, type FilaDoDestino } from './loteApi';
import { rotuloCurto } from './pecasDoLote';

export const FILAS_KEY = ['shorts', 'lote', 'filas'] as const;

export function useFilas(plataformas: string[], entrando: number, ligado = true) {
  return useQuery({
    queryKey: [...FILAS_KEY, plataformas, entrando],
    queryFn: () => loteApi.verFilas(plataformas, entrando),
    enabled: ligado && plataformas.length > 0,
    // Como a agenda: um lote disparado há pouco já mudou a resposta.
    staleTime: 0,
  });
}

export function FrasesDaFila({ filas, comRede = true }: { filas: FilaDoDestino[]; comRede?: boolean }) {
  if (filas.length === 0) return null;
  return (
    <ul className="space-y-1" aria-label="Situação da fila">
      {filas.map((fila) => (
        <li key={fila.plataforma} className="flex items-start gap-1.5 text-micro text-fg-2">
          <Icon name={fila.grande ? 'trending-up' : 'clock'} className="mt-px shrink-0" />
          <span>
            {comRede && <b className="font-medium text-fg">{rotuloCurto(fila.plataforma)}: </b>}
            {fila.frase}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** A fila de uma rede só, para o envio avulso (um entrando) e a tela de Canais (nenhum). */
export function FilaDaRede({ plataforma, entrando = 0 }: { plataforma: string; entrando?: number }) {
  const { data } = useFilas([plataforma], entrando);
  return <FrasesDaFila filas={data?.filas ?? []} comRede={false} />;
}
