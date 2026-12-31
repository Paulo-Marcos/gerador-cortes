import { useEffect, useEffectEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { ACERTO_POR_IA_KEY } from '@/features/analises/useAcertoPorIa';
import { avaliacaoBrutoApi, type AvaliacaoBruto, type Julgamento } from './api/avaliacaoBruto';
import { avaliacaoBrutoKey } from './useAvaliacaoBruto';

// RN-92: a IA acertou neste motivo? O operador marca; sem a marca, o app deduz pelo que ele fez
// no corte, e só nas notas cujos motivos ele abriu.

function useGuardarANota(corteId: string) {
  const qc = useQueryClient();
  return (avaliacao: AvaliacaoBruto | null) => {
    qc.setQueryData(avaliacaoBrutoKey(corteId), avaliacao);
    void qc.invalidateQueries({ queryKey: ACERTO_POR_IA_KEY });
  };
}

/** Os motivos desta nota estão na tela. Se o registro falhar, a próxima abertura tenta de novo. */
export function useRegistrarAbertura(corteId: string, avaliacao: AvaliacaoBruto | null | undefined) {
  const guardar = useGuardarANota(corteId);
  const { mutate } = useMutation({ mutationFn: avaliacaoBrutoApi.registrarAbertura, onSuccess: guardar });
  const registrar = useEffectEvent((id: string) => mutate(id));
  const porAbrir = avaliacao?.aberta === false ? avaliacao.id : null;
  useEffect(() => {
    if (porAbrir) registrar(porAbrir);
  }, [porAbrir]);
}

interface Marca {
  avaliacaoId: string;
  indice: number;
  /** `null` desfaz a marca. */
  julgamento: Julgamento | null;
}

export function useJulgarMotivo(corteId: string) {
  return useMutation({
    mutationFn: (m: Marca) => avaliacaoBrutoApi.julgar(m.avaliacaoId, m.indice, m.julgamento),
    onSuccess: useGuardarANota(corteId),
  });
}
