import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import type { Corte } from '@/types/models';
import { sincroniaPorParteApi } from '../api/sincroniaPorParte';
import type { SincroniaPorParte } from './useSomDoCorte';
import { useCorte } from '../useCortes';
import { doProximoBruto, pedacosDaPrevia, type ParteDaSincronia, type SincroniaMedida } from './regrasDaParte';

/** O que a pergunta do som precisa para ajustar uma parte (RN-64). */
export interface PartesDoSom {
  corte: Pick<Corte, 'inicio_seg' | 'fim_seg'> & Partial<Pick<Corte, 'arquivo_clip_path'>>;
  lista: ParteDaSincronia[];
  mudar: (partes: ParteDaSincronia[]) => void;
  medida?: SincroniaMedida;
  falhou: boolean;
  currentTime: number;
  /** Toca o player a partir deste ponto da live. */
  tocarDe: (seg: number) => void;
}

interface Entrada {
  corte: Corte;
  statusDoBruto?: string;
  ajusteInteiroMs: number;
  currentTime: number;
  onMudar: (partes: ParteDaSincronia[]) => void;
  onTocarDe: (seg: number) => void;
}

const VAZIA: ParteDaSincronia[] = [];

export function usePartesDaSincronia({ corte, statusDoBruto, ajusteInteiroMs, currentTime, onMudar, onTocarDe }: Entrada): SincroniaPorParte {
  // A versão do corte e o status do bruto na chave: bordas e trechos mudam onde a
  // automática age, e o bruto pronto muda o "já corrige".
  const { dataUpdatedAt } = useCorte(corte.id);
  const consulta = useQuery({
    queryKey: ['sincronia-por-parte', corte.id, dataUpdatedAt, statusDoBruto] as const,
    queryFn: () => sincroniaPorParteApi.obter(corte.id),
    // Relendo o mesmo corte, a lista fica na tela; a de outro corte nunca aparece.
    placeholderData: (anterior, query) => (query?.queryKey[1] === corte.id ? anterior : undefined),
  });
  const medida = consulta.data;
  const lista = corte.sincronia_por_parte ?? VAZIA;
  const pedacos = useMemo(
    () => pedacosDaPrevia(lista, doProximoBruto(medida), ajusteInteiroMs),
    [lista, medida, ajusteInteiroMs],
  );
  const partes: PartesDoSom = {
    corte,
    lista,
    mudar: onMudar,
    medida,
    falhou: consulta.isError,
    currentTime,
    tocarDe: onTocarDe,
  };
  return { partes, naPrevia: { pedacos, caixas: medida?.caixas } };
}
