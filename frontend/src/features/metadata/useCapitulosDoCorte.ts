import { useEffect, useRef } from 'react';
import { useMutation } from '@tanstack/react-query';
import { useToast } from '@/components/ui/toaster';
import { mensagemErro } from '@/lib/mensagemErro';
import type { MetadadoCorte } from '@/types/models';
import { metadadosApi, type MetadadoPatch } from './api/metadados';

// RN-74: a lista de capítulos antiga ou torta se conserta sozinha, uma vez, ao abrir o corte.
export function useCapitulosDoCorte(
  corteId: string,
  meta: MetadadoCorte | undefined,
  card: {
    reler: () => void;
    textoNaoSalvo: () => MetadadoPatch;
    oferecerDesfazer: (versao: MetadadoPatch) => void;
  },
) {
  const { notify } = useToast();
  const conserto = useMutation({
    mutationFn: () => metadadosApi.consertarCapitulos(corteId),
    onSuccess: ({ consertou }) => {
      if (consertou) notify('Tempo dos capítulos acertado.', { tone: 'success' });
    },
    onError: (erro) => notify(mensagemErro(erro, 'Erro ao acertar os capítulos.'), { tone: 'error' }),
    onSettled: card.reler,
  });
  const refazer = useMutation({
    mutationFn: () => metadadosApi.refazerCapitulos(corteId),
    onMutate: () => ({
      descricao_youtube: card.textoNaoSalvo().descricao_youtube ?? meta?.descricao_youtube ?? '',
    }),
    onSuccess: (_resposta, _vazio, antes) => {
      notify('Capítulos refeitos.', { tone: 'success' });
      // A lista de antes volta no "Desfazer", como no Regerar (D-746).
      card.oferecerDesfazer(antes);
      card.reler();
    },
    onError: (erro) => notify(mensagemErro(erro, 'Erro ao refazer os capítulos.'), { tone: 'error' }),
  });

  // Só o que já estava torto ao abrir: a linha que o operador está escrevendo não chama a IA.
  const jaAbriu = useRef(false);
  const { mutate: consertar } = conserto;
  useEffect(() => {
    if (!meta || jaAbriu.current) return;
    jaAbriu.current = true;
    if (meta.capitulos_a_consertar) consertar();
  }, [meta, consertar]);

  return {
    consertando: conserto.isPending,
    refazendo: refazer.isPending,
    refazer: () => refazer.mutate(),
  };
}

export type CapitulosDoCorte = ReturnType<typeof useCapitulosDoCorte>;
