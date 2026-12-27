import { useState } from 'react';
import { queryOptions, useQueries, useQueryClient } from '@tanstack/react-query';
import { mensagemErro } from '@/lib/mensagemErro';
import { useDeleteLayoutPreset } from '@/shared/palco/useLayoutPresets';
import { useRelerOPalco } from './relerOPalco';
import { shortsApi } from './shortsApi';

type QuemSegue = Awaited<ReturnType<typeof shortsApi.quemSegueOPalco>>;

const contar = (n: number, um: string, varios: string) => (n === 0 ? [] : [`${n} ${n === 1 ? um : varios}`]);

const alguemSegue = (quem: QuemSegue) => quem.cortes > 0 || quem.lives > 0 || quem.canal;

/** A pergunta antes de apagar: quem segue o preset passa a herdar, e isso não se vê daqui (RN-81). */
export function perguntaDeApagar(nome: string, quem: QuemSegue | null): string {
  const pergunta = `Apagar o preset de palco "${nome}"?`;
  if (!quem) return `${pergunta} Não consegui conferir quais cortes, lives ou canal o usam: os que usarem passam a herdar.`;
  const usam = [...contar(quem.cortes, 'corte', 'cortes'), ...contar(quem.lives, 'live', 'lives'), ...(quem.canal ? ['o canal'] : [])];
  if (!alguemSegue(quem)) return pergunta;
  const lista = usam.length > 1 ? `${usam.slice(0, -1).join(', ')} e ${usam.at(-1)}` : usam[0];
  const frases = [pergunta, `Quem o usa como palco padrão: ${lista}. Sem ele, passa a valer o do nível de cima.`];
  if (quem.cortes_com_ajustes > 0) {
    const n = quem.cortes_com_ajustes;
    frases.push(`${n} ${n === 1 ? 'corte tem' : 'cortes têm'} ajustes feitos à mão no palco, que saem junto.`);
  }
  return frases.join(' ');
}

// Sob o prefixo do palco padrão: o que relê o padrão dos cortes relê também quem segue cada preset.
const lerQuemSegue = (id: string) =>
  queryOptions({
    queryKey: ['shorts', 'palco-padrao', 'quem-segue', id],
    queryFn: () => shortsApi.quemSegueOPalco(id),
    staleTime: 0,
  });

const SEM_LISTA: readonly { id: string }[] = [];

/**
 * Apaga um preset de palco depois de dizer quem o segue.
 *
 * `daLista`: os presets que têm o botão à vista. Quem os segue já é lido com a lista aberta, e o
 * que ninguém segue sai no clique, como sempre saiu.
 */
export function useApagarPalco(daLista = SEM_LISTA) {
  const qc = useQueryClient();
  const remover = useDeleteLayoutPreset(useRelerOPalco());
  const [conferindo, setConferindo] = useState(false);
  useQueries({ queries: daLista.map(({ id }) => lerQuemSegue(id)) });

  const podeApagar = async ({ id, nome }: Preset) => {
    const lida = daLista.some((preset) => preset.id === id) && qc.getQueryState<QuemSegue>(lerQuemSegue(id).queryKey);
    if (lida) {
      const segue = lida.data && alguemSegue(lida.data);
      return !(segue || lida.status === 'error') || confirm(perguntaDeApagar(nome, lida.data ?? null));
    }
    setConferindo(true);
    const quem = await qc.fetchQuery(lerQuemSegue(id)).catch(() => null);
    setConferindo(false);
    return confirm(perguntaDeApagar(nome, quem));
  };
  const apagar = async (preset: Preset, aoApagar?: () => void) => {
    if (await podeApagar(preset)) remover.mutate(preset.id, { onSuccess: aoApagar });
  };
  return {
    apagar,
    apagando: conferindo || remover.isPending,
    erro: remover.error ? mensagemErro(remover.error, 'erro desconhecido') : undefined,
  };
}

interface Preset {
  id: string;
  nome: string;
}
