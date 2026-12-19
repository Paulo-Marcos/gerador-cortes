import { useEffect } from 'react';
import { type QueryClient, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useToast } from '@/components/ui/toaster';
import type { StatusBrutoResponse } from '@/types/models';
import { brutoApi, type GerarBrutoOpcoes } from './api/bruto';
import { invalidaCorte, useCorte } from './useCortes';
import { atualizarLegendasDoCorte } from '@/features/shorts/legendasDoCorte';
import { mensagemErro } from '@/lib/mensagemErro';

// O vídeo bruto do corte: o status, os passos e a geração. D-723: saiu do useEditor.

export const statusBrutoKey = (id: string) => ['corte', id, 'status-bruto'] as const;

const emAndamento = (status?: string) => status === 'processando' || status === 'cortando';

/** D-1008: a geração leva minutos e o toast dura segundos; quem fica dizendo
 * que o bruto está sendo processado é o selo do player. */
export function seloDoPlayer(brutoPronto: boolean, status?: string) {
  if (emAndamento(status)) return 'BRUTO · processando…';
  return brutoPronto ? 'BRUTO · pronto' : 'VÍDEO ORIGINAL';
}

// O tempo que o toast fica na tela (toaster.tsx).
const DURACAO_DO_AVISO_MS = 3200;
let ultimoAvisoDeOcupado = -Infinity;

/** D-1008: o gesto ignorado por já haver geração em andamento também responde;
 * calado, parecia que o atalho não tinha funcionado. Com a tecla segurada o
 * atalho dispara a cada repetição, e o aviso na tela já diz tudo. */
export function avisarSeBrutoOcupado(
  ocupado: boolean,
  notify: (mensagem: string, opcoes: { tone: 'info' }) => unknown,
) {
  if (ocupado && Date.now() - ultimoAvisoDeOcupado >= DURACAO_DO_AVISO_MS) {
    ultimoAvisoDeOcupado = Date.now();
    notify('O bruto deste corte já está sendo processado.', { tone: 'info' });
  }
  return ocupado;
}

/** D-973: o bruto só fica pronto depois de ressincronizar a transcrição do
 * corte; quando a geração termina, a legenda guardada do short ficou velha. */
export async function buscarStatusBruto(qc: QueryClient, corteId: string) {
  const antes = qc.getQueryData<StatusBrutoResponse>(statusBrutoKey(corteId))?.status;
  const agora = await brutoApi.statusClipBruto(corteId);
  if (emAndamento(antes) && !emAndamento(agora.status)) void atualizarLegendasDoCorte(qc, corteId);
  return agora;
}

export function useStatusBruto(corteId: string | undefined) {
  const qc = useQueryClient();
  // D-1044: o status diz se o bruto ficou para trás, e o corte muda por várias portas
  // (PATCH, riscar, restaurar, desfazer, arranjo). Reler pela versão do corte não
  // depende de cada mutação lembrar disso.
  const versaoDoCorte = useCorte(corteId).dataUpdatedAt;
  useEffect(() => {
    if (corteId && versaoDoCorte) void qc.invalidateQueries({ queryKey: statusBrutoKey(corteId) });
  }, [qc, corteId, versaoDoCorte]);
  return useQuery({
    queryKey: statusBrutoKey(corteId ?? ''),
    queryFn: () => buscarStatusBruto(qc, corteId!),
    enabled: !!corteId,
    // Polling enquanto o backend processa ('cortando' é o valor real enviado).
    // 2,5s para o botão liberar logo que o vídeo fica pronto (antes era 15s).
    refetchInterval: (query) => {
      return emAndamento(query.state.data?.status) ? 2_500 : false;
    },
  });
}

// F-038 — passos do gerar/regerar bruto, para o dropdown de acompanhamento.
// Faz polling enquanto o bruto processa (ativo) OU enquanto algum passo do
// backend ainda está rodando (ex.: cenas via Claude depois do vídeo pronto).
export function useBrutoProgress(corteId: string | undefined, ativo: boolean) {
  return useQuery({
    queryKey: ['corte', corteId, 'bruto-progress'],
    queryFn: () => brutoApi.brutoProgress(corteId!),
    enabled: !!corteId,
    refetchInterval: (query) => {
      const passos =
        (query.state.data as { passos?: { status: string }[] } | undefined)?.passos ?? [];
      const rodando = passos.some((p) => p.status === 'rodando');
      return ativo || rodando ? 1_500 : false;
    },
  });
}

export function useGerarBruto(corteId: string, projetoId?: string) {
  const qc = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    // D-160 — opts opcionais gateiam transcrição/cenas na regeração; ausência
    // (1ª geração) faz o backend rodar a cadeia completa.
    mutationFn: (opts?: GerarBrutoOpcoes) => brutoApi.cortarClipBruto(corteId, opts),
    // Optimistic update: marca o status como 'cortando' antes mesmo da
    // requisição voltar.  Sem isso, a API retorna em ~100ms (porque é
    // fire-and-forget) e o polling só refetcha 2s depois — nessa janela
    // o botão "Regerar bruto" volta a ficar disponível, e cliques rápidos
    // do usuário disparam uma nova confirmação de 2 cliques (4 cliques no
    // total para 1 geração).
    onMutate: async () => {
      // D-1008: avisa no gesto, sem esperar a resposta da API.
      notify('Processando o bruto do corte…', { tone: 'info' });
      await qc.cancelQueries({ queryKey: statusBrutoKey(corteId) });
      const previous = qc.getQueryData<StatusBrutoResponse>(statusBrutoKey(corteId));
      qc.setQueryData<StatusBrutoResponse>(statusBrutoKey(corteId), {
        corte_id: corteId,
        status: 'cortando',
        clip_gerado: false,
        bruto_defasado: false,
        clip_path: previous?.clip_path ?? '',
      });
      return { previous };
    },
    onSuccess: () => {
      // Refetcha pra confirmar com a verdade do backend (caso o status
      // tenha avançado pra "pronto" ou "erro" muito rápido).
      qc.invalidateQueries({ queryKey: statusBrutoKey(corteId) });
      invalidaCorte(qc, corteId, projetoId);
      // Se ninguém acompanhar o status até o fim, a prévia ao menos relê ao abrir.
      void atualizarLegendasDoCorte(qc, corteId);
    },
    onError: (error, _vars, context) => {
      // Reverte o otimismo em caso de erro real (ex.: 404, 500).
      if (context && typeof context === 'object' && 'previous' in context) {
        const previous = (context as { previous?: StatusBrutoResponse }).previous;
        if (previous) qc.setQueryData(statusBrutoKey(corteId), previous);
        else qc.invalidateQueries({ queryKey: statusBrutoKey(corteId) });
      }
      notify(mensagemErro(error, 'Erro ao gerar bruto.'), { tone: 'error' });
    },
  });
}
