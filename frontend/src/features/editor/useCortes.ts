import { chaveDoParecer } from './api/sincroniaPorParte';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useToast } from '@/components/ui/toaster';
import { corteKey, cortesProjetoKey } from '@/shared/chavesDeCache';
import type { AdicionarDesvioRequest, Corte } from '@/types/models';
import { cortesApi, type AtualizarCorteRequest } from './api/cortes';
import { metadadosApi } from '@/features/metadata/api/metadados';
import { atualizarLegendasDoCorte } from '@/features/shorts/legendasDoCorte';
import { mensagemErro } from '@/lib/mensagemErro';
import { avisarDaJuncao } from './avisoDaJuncao';

// O corte na edição: ler, editar, reordenar, dividir, juntar, aprovar, excluir,
// as marcas (Fire, leitura) e os trechos a remover. D-723: saiu do useEditor.

export { corteKey, cortesProjetoKey };

export function useCortesProjeto(projetoId: string | undefined) {
  return useQuery({
    queryKey: cortesProjetoKey(projetoId ?? ''),
    queryFn: () => cortesApi.listarCortes(projetoId!),
    enabled: !!projetoId,
    staleTime: 5_000,
  });
}

export function useCorte(corteId: string | undefined) {
  return useQuery({
    queryKey: corteKey(corteId ?? ''),
    queryFn: () => cortesApi.obterCorte(corteId!),
    enabled: !!corteId,
    staleTime: 1_000,
  });
}

export function invalidaCorte(
  qc: ReturnType<typeof useQueryClient>,
  corteId: string,
  projetoId?: string,
) {
  qc.invalidateQueries({ queryKey: corteKey(corteId) });
  if (projetoId) qc.invalidateQueries({ queryKey: cortesProjetoKey(projetoId) });
}

/** D-973: as chaves do PATCH que fazem o backend ressincronizar a transcrição
 * (`_depois_de_gravar`). As outras (status, layout) não mexem no texto. */
const ressincroniza = (patch: AtualizarCorteRequest) =>
  patch.desvios != null || patch.inicio_seg != null || patch.fim_seg != null;

/** RN-72: as regiões vão com o bruto em que foram desenhadas. Se ele foi trocado e esta tela
 * ainda não viu, o backend as leva para o tempo do novo. */
export function comOBrutoDasRegioes(patch: AtualizarCorteRequest, corte: Corte | undefined): AtualizarCorteRequest {
  if (!patch.layout_youtube?.regioes || !corte?.arquivo_clip_path) return patch;
  return { ...patch, layout_youtube: { ...patch.layout_youtube, bruto_das_regioes: corte.arquivo_clip_path } };
}

export function useAtualizarCorte(corteId: string, projetoId?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: AtualizarCorteRequest) =>
      cortesApi.atualizarCorte(corteId, comOBrutoDasRegioes(patch, qc.getQueryData<Corte>(corteKey(corteId)))),
    onSuccess: (data, patch) => {
      qc.setQueryData(corteKey(corteId), data);
      if (projetoId) qc.invalidateQueries({ queryKey: cortesProjetoKey(projetoId) });
      if (patch.layout_youtube) void qc.invalidateQueries({ queryKey: chaveDoParecer(corteId) });
      if (ressincroniza(patch)) void atualizarLegendasDoCorte(qc, corteId);
    },
  });
}

// F-057: reordena cortes do projeto. Optimistic update na lista para a UI
// nao piscar enquanto o backend processa.
export function useReordenarCortes(projetoId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (cortesIds: string[]) => cortesApi.reordenarCortes(projetoId, cortesIds),
    onMutate: async (cortesIds) => {
      await qc.cancelQueries({ queryKey: cortesProjetoKey(projetoId) });
      const anterior = qc.getQueryData<Corte[]>(cortesProjetoKey(projetoId));
      if (anterior) {
        const porId = new Map(anterior.map((c) => [c.id, c] as const));
        const otimista = cortesIds
          .map((id, i) => {
            const c = porId.get(id);
            return c ? { ...c, numero: i + 1 } : null;
          })
          .filter((c): c is Corte => c !== null);
        qc.setQueryData(cortesProjetoKey(projetoId), otimista);
      }
      return { anterior };
    },
    onError: (_err, _ids, ctx) => {
      if (ctx?.anterior) {
        qc.setQueryData(cortesProjetoKey(projetoId), ctx.anterior);
      }
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: cortesProjetoKey(projetoId) });
    },
  });
}

/** F-057: helper para mover um corte 1 posicao para cima/baixo (-1 ou +1).
 *  Recebe a lista corrente como `{id}[]` (suporta tanto Corte quanto
 *  StatusExportCorte mapeado) e devolve a nova ordem dos ids ou null se a
 *  movimentacao sair dos limites. */
export function moverCorte(
  cortes: ReadonlyArray<{ id: string }>,
  corteId: string,
  delta: -1 | 1,
): string[] | null {
  const idx = cortes.findIndex((c) => c.id === corteId);
  if (idx < 0) return null;
  const novoIdx = idx + delta;
  if (novoIdx < 0 || novoIdx >= cortes.length) return null;
  const reordenados = cortes.slice();
  [reordenados[idx], reordenados[novoIdx]] = [reordenados[novoIdx], reordenados[idx]];
  return reordenados.map((c) => c.id);
}

// F-061: divide o corte em dois no ponto do ponteiro. Atualiza o cache do
// corte original e invalida a lista do projeto para o novo corte aparecer no
// menu de cortes. Retorna [original, novo].
export function useDividirCorte(corteId: string, projetoId?: string) {
  const qc = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (body: { ponto_seg?: number; ponto_hms?: string }) =>
      cortesApi.dividirCorte(corteId, body),
    onSuccess: (cortes) => {
      const [original] = cortes;
      if (original) qc.setQueryData(corteKey(original.id), original);
      invalidaCorte(qc, corteId, projetoId);
      void atualizarLegendasDoCorte(qc, corteId);
      notify('Corte dividido em dois.', { tone: 'success' });
    },
    onError: (error) => {
      notify(mensagemErro(error, 'Erro ao dividir corte.'), { tone: 'error' });
    },
  });
}

// D-575: funde o corte com o vizinho seguinte. O sobrevivente pode ser OUTRO
// corte (quem comeca antes ganha), entao o cache do corte da rota tambem cai —
// se ele foi o absorvido, agora esta riscado (D-1097).
export function useJuntarCortes(corteId: string, projetoId?: string) {
  const qc = useQueryClient();
  const { notify, dismiss } = useToast();
  return useMutation({
    mutationFn: (body: { outro_corte_id?: string } = {}) => cortesApi.juntarCortes(corteId, body),
    onSuccess: (corte, body) => {
      qc.setQueryData(corteKey(corte.id), corte);
      invalidaCorte(qc, corteId, projetoId);
      void atualizarLegendasDoCorte(qc, corteId);
      void atualizarLegendasDoCorte(qc, corte.id);
      const outro = body?.outro_corte_id;
      const riscado = outro === corte.id ? corteId : outro;
      avisarDaJuncao(
        { notify, dismiss },
        riscado
          ? async () => {
              await cortesApi.trazerDeVolta(riscado);
              invalidaCorte(qc, riscado, projetoId);
            }
          : undefined,
      );
    },
    onError: (error) => {
      notify(mensagemErro(error, 'Erro ao juntar cortes.'), { tone: 'error' });
    },
  });
}

export function useAprovar(corteId: string, projetoId?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => cortesApi.aprovarCorte(corteId),
    onSuccess: () => invalidaCorte(qc, corteId, projetoId),
  });
}

export function useToggleFire(corteId: string, projetoId?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => metadadosApi.toggleFireMeta(corteId),
    onSuccess: () => {
      invalidaCorte(qc, corteId, projetoId);
      qc.invalidateQueries({ queryKey: ['metadado', corteId] });
    },
  });
}

export function useToggleLeitura(corteId: string, projetoId?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (corteAtual: Corte) =>
      cortesApi.atualizarCorte(corteId, { is_leitura: corteAtual.is_leitura ? 0 : 1 }),
    onSuccess: (data) => {
      qc.setQueryData(corteKey(corteId), data);
      if (projetoId) qc.invalidateQueries({ queryKey: cortesProjetoKey(projetoId) });
      qc.invalidateQueries({ queryKey: ['metadado', corteId] });
    },
  });
}

export function useSincronizarTranscricao(corteId: string) {
  const qc = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: () => cortesApi.sincronizarTranscricao(corteId),
    onSuccess: (data) => {
      qc.setQueryData(corteKey(corteId), data);
      void atualizarLegendasDoCorte(qc, corteId);
    },
    // D-1040: o aviso do trecho manda para este botão; calado, ele parece ter resolvido.
    onError: () => notify('Não foi possível atualizar a transcrição. Ela continua desatualizada.', { tone: 'error' }),
  });
}

export function usePromptDesvios(corteId: string, enabled: boolean) {
  return useQuery({
    queryKey: ['corte', corteId, 'desvios', 'prompt'],
    queryFn: () => cortesApi.obterPromptDesvios(corteId),
    enabled,
    staleTime: 60_000,
  });
}

export function useImportarDesvios(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (trechos: unknown[]) => cortesApi.importarDesvios(corteId, trechos),
    onSuccess: (data) => {
      qc.setQueryData(corteKey(corteId), data);
      void atualizarLegendasDoCorte(qc, corteId);
    },
  });
}

export function useAnalisarDesvios(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (limparAnteriores: boolean) => cortesApi.analisarDesviosCorte(corteId, limparAnteriores),
    onSuccess: (data) => {
      qc.setQueryData(corteKey(corteId), data);
      void atualizarLegendasDoCorte(qc, corteId);
    },
  });
}

export function useAdicionarDesvio(corteId: string) {
  const qc = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (body: AdicionarDesvioRequest) => cortesApi.adicionarDesvio(corteId, body),
    onSuccess: (data) => {
      const antes = qc.getQueryData<Corte>(corteKey(corteId))?.desvios?.length;
      qc.setQueryData(corteKey(corteId), data);
      // D-1040: o trecho gravou; o que ficou para trás foi a transcrição.
      if (data.sincronia_falhou) {
        notify('Trecho gravado, mas a transcrição não acompanhou. Use Atualizar transcrição.', { tone: 'warning' });
      } else if (data.desvios.length === antes) {
        // O mesmo intervalo não entra de novo, e o `+` da lista manda sempre o mesmo marcador.
        notify('Esse trecho já está na lista. Ajuste e salve o atual para adicionar outro.', { tone: 'info' });
      }
    },
    // D-1040: a falha não diz se o trecho gravou. Quem diz é a lista recarregada, e
    // repetir o mesmo intervalo não duplica.
    onError: () => {
      void qc.invalidateQueries({ queryKey: corteKey(corteId) });
      notify('Não foi possível confirmar o trecho. Se ele não aparecer na lista, tente de novo.', { tone: 'error' });
    },
  });
}

export function useRemoverDesvio(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (desvioIndex: number) => cortesApi.removerDesvio(corteId, desvioIndex),
    onSuccess: (data) => {
      qc.setQueryData(corteKey(corteId), data);
      void atualizarLegendasDoCorte(qc, corteId);
    },
  });
}

// D-1017 (RN-36): os trechos riscados voltam um a um, ou a rodada da IA sai inteira.
export function useRestaurarDesvio(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (indice: number) => cortesApi.restaurarDesvio(corteId, indice),
    onSuccess: (data) => {
      qc.setQueryData(corteKey(corteId), data);
      void atualizarLegendasDoCorte(qc, corteId);
    },
  });
}

export function useDesfazerRodada(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => cortesApi.desfazerRodada(corteId),
    onSuccess: (data) => {
      qc.setQueryData(corteKey(corteId), data);
      void atualizarLegendasDoCorte(qc, corteId);
    },
  });
}

// D-1089 (P10): mexe na borda, então o líquido e as legendas mudam como no desfazer.
export function useVoltarABordaDaIa(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (indice: number) => cortesApi.voltarABordaDaIa(corteId, indice),
    onSuccess: (data) => {
      qc.setQueryData(corteKey(corteId), data);
      void atualizarLegendasDoCorte(qc, corteId);
    },
  });
}

/** D-1093 (P9): "Tirar todos" ou "Manter todos" os silêncios do app. */
export type DecisaoDoSilencio = 'tirar' | 'manter';

// Muda o que sai do corte, então o líquido e as legendas mudam como no desfazer.
export function useDecidirOsSilencios(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (decisao: DecisaoDoSilencio) =>
      decisao === 'tirar' ? cortesApi.tirarSilencios(corteId) : cortesApi.manterSilencios(corteId),
    onSuccess: (data) => {
      qc.setQueryData(corteKey(corteId), data);
      void atualizarLegendasDoCorte(qc, corteId);
    },
  });
}

// D-998: dispensa o alerta "conferir". Desvios e líquido não mudam, então as
// legendas do corte não precisam ser refeitas.
export function useMarcarAlertaConferido(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (alertaId: string) => cortesApi.marcarAlertaConferido(corteId, alertaId),
    onSuccess: (data) => qc.setQueryData(corteKey(corteId), data),
  });
}
