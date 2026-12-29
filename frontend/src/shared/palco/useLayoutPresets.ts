/**
 * Hooks de presets de layout YouTube (F-048).
 *
 * `useLayoutPresets({ tipo })` lista os presets de um tipo (ou todos);
 * `useSaveLayoutPreset` cria; `useUpdateLayoutPreset` renomeia/atualiza payload;
 * `useDeleteLayoutPreset` remove. Todas as mutacoes invalidam a query base.
 */

import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';

import { layoutPresetsApi } from './layoutPresetsApi';
import type {
  AtualizarLayoutPresetRequest,
  CriarLayoutPresetRequest,
  LayoutPreset,
  LayoutPresetTipo,
} from '@/types/presets';

const LAYOUT_PRESETS_KEY = ['layout-presets'] as const;

function queryKey(tipo?: LayoutPresetTipo) {
  return tipo ? ([...LAYOUT_PRESETS_KEY, tipo] as const) : LAYOUT_PRESETS_KEY;
}

export function useLayoutPresets(options: { tipo?: LayoutPresetTipo } = {}) {
  const { tipo } = options;
  return useQuery({
    queryKey: queryKey(tipo),
    queryFn: () => layoutPresetsApi.listarLayoutPresets(tipo),
    staleTime: 30_000,
  });
}

/**
 * O preset que o servidor acabou de devolver entra nas listas na hora. Só invalidar deixava a
 * versão antiga no cache até a releitura chegar: reabrir o editor nesse intervalo o fazia nascer
 * do preset velho, e salvar de novo desfazia a mudança anterior.
 */
function guardarNasListas(qc: QueryClient, salvo: LayoutPreset) {
  for (const [chave, lista] of qc.getQueriesData<LayoutPreset[]>({ queryKey: LAYOUT_PRESETS_KEY })) {
    const tipoDaLista = chave[LAYOUT_PRESETS_KEY.length];
    if (!lista || (tipoDaLista && tipoDaLista !== salvo.tipo)) continue;
    const existe = lista.some((preset) => preset.id === salvo.id);
    qc.setQueryData(
      chave,
      existe ? lista.map((preset) => (preset.id === salvo.id ? salvo : preset)) : [salvo, ...lista],
    );
  }
  void qc.invalidateQueries({ queryKey: LAYOUT_PRESETS_KEY });
}

/** `aoMudar`, nos três, roda mesmo com a tela já fechada; o `onSuccess` do `mutate`, não. */
export function useSaveLayoutPreset(aoMudar?: () => void) {
  const qc = useQueryClient();
  return useMutation<LayoutPreset, Error, CriarLayoutPresetRequest>({
    mutationFn: (body) => layoutPresetsApi.criarLayoutPreset(body),
    onSuccess: (salvo) => {
      guardarNasListas(qc, salvo);
      aoMudar?.();
    },
  });
}

export function useUpdateLayoutPreset(aoMudar?: () => void) {
  const qc = useQueryClient();
  return useMutation<LayoutPreset, Error, { id: string; body: AtualizarLayoutPresetRequest }>({
    mutationFn: ({ id, body }) => layoutPresetsApi.atualizarLayoutPreset(id, body),
    onSuccess: (salvo) => {
      guardarNasListas(qc, salvo);
      aoMudar?.();
    },
  });
}

export function useDeleteLayoutPreset(aoMudar?: () => void) {
  const qc = useQueryClient();
  return useMutation<void, Error, string | { id: string; soSeLivre: boolean }>({
    mutationFn: (alvo) =>
      typeof alvo === 'string'
        ? layoutPresetsApi.deletarLayoutPreset(alvo)
        : layoutPresetsApi.deletarLayoutPreset(alvo.id, alvo.soSeLivre),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: LAYOUT_PRESETS_KEY });
      aoMudar?.();
    },
  });
}
