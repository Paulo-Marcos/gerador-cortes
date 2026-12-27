import { useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { PALCO_DO_ESCOPO_KEY, useGravarPalcoDoEscopo } from '@/features/channels/palcoDoEscopo';
import { useCorte } from '@/features/editor/useCortes';
import type { LayoutPreset, PalcoShortPreset } from '@/types/presets';
import { semJanela } from './janelasDoPalco';
import { shortsApi } from './shortsApi';
import { gravacaoKey, relerJuntas } from './trocarPadrao';
import { PALCO_KEY, shortsDoCorteKey } from './useShortsDoCorte';

// RN-81: os degraus acima do corte na cascata do palco. Cada nível só guarda qual preset é o
// dele; quem não escolheu lê o do nível de cima na hora, e nada desce gravado.

export type NivelAcima = 'live' | 'canal';

/** Outros cortes abertos antes também herdam: o padrão de todos é relido, não só o deste. */
function relerOHerdado(qc: QueryClient, corteId: string) {
  void qc.invalidateQueries({ queryKey: PALCO_KEY });
  void qc.invalidateQueries({ queryKey: PALCO_DO_ESCOPO_KEY });
  return relerJuntas(qc, ['shorts', 'palco-padrao'], shortsDoCorteKey(corteId));
}

/** Diz qual é o palco da live ou do canal; `''` tira. */
export function useDefinirPalcoAcima(corteId: string, nivel: NivelAcima) {
  const qc = useQueryClient();
  const projetoId = useCorte(corteId).data?.projeto_id;
  const gravacao = useMutation({
    mutationKey: gravacaoKey(corteId, 'palco', nivel),
    mutationFn: (presetId: string) =>
      nivel === 'live' ? shortsApi.definirPalcoDaLive(projetoId ?? '', presetId) : shortsApi.definirPalcoDoCanal(presetId),
    onSuccess: () => relerOHerdado(qc, corteId),
    // A resposta pode ter se perdido depois de gravar: quem diz o que ficou é o servidor.
    onError: () => void qc.invalidateQueries({ queryKey: ['shorts', 'palco-padrao'] }),
  });
  return { gravacao, pronto: nivel === 'canal' || Boolean(projetoId) };
}

/** Tira do corte o nome, o @ e o contorno próprios: passam a valer os do palco herdado. */
export function useUsarOsDoPalcoHerdado(corteId: string) {
  const qc = useQueryClient();
  const projetoId = useCorte(corteId).data?.projeto_id;
  const gravar = useGravarPalcoDoEscopo();
  const gravacao = useMutation({
    mutationKey: gravacaoKey(corteId, 'palco', 'ajustes'),
    mutationFn: () =>
      gravar.mutateAsync({ escopo: 'corte', tipo: 'short', projeto_id: projetoId ?? '', corte_id: corteId, componentes: null }),
    onSuccess: () => relerOHerdado(qc, corteId),
  });
  return { gravacao, pronto: Boolean(projetoId) };
}

/** Preset sem janela marcada só monta onde o corte tem região marcada; `false` = o operador desistiu. */
export function confirmarSemJanelaParaTodos(preset: Pick<LayoutPreset, 'nome' | 'payload'> | undefined, nivel: NivelAcima): boolean {
  const deQuem = nivel === 'live' ? 'da live' : 'do canal';
  if (!preset) return confirm(`Não consegui conferir se este palco tem janela marcada. Usar como o palco ${deQuem} assim mesmo?`);
  if (!semJanela(preset.payload as Partial<PalcoShortPreset>)) return true;
  return confirm(
    `O palco “${preset.nome}” não tem janela marcada: nos cortes sem região marcada, o short sai sem palco, ` +
      `só com o recorte 9:16. Usar como o palco ${deQuem} assim mesmo?`,
  );
}
