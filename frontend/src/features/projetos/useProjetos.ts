import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useToast } from '@/components/ui/toaster';
import { projetosApi, type CriarProjetoRequest } from '@/features/projetos/api';
import { marcarAnaliseRetomada } from '@/shared/analiseRetomada';
import { pedidosQueTranscrevemKey, projetoKey } from '@/shared/chavesDeCache';
import { mensagemDaLimpeza } from '@/features/projetos/limpezaDoProjeto';
import { mensagemErro } from '@/lib/mensagemErro';
import type { Projeto, StatusProjeto } from '@/types/models';

const PROJETOS_KEY = ['projetos'] as const;

const STATUS_ATIVOS: ReadonlySet<StatusProjeto> = new Set([
  'baixando',
  'transcrevendo',
  'analisando',
]);
const POLL_ATIVO_MS = 3_000;
const POLL_IDLE_MS = 30_000;

/** Alguma live anda sozinha? Inclui a que ainda só espera a vez da análise (RN-61). */
export function temProjetoAtivo(projetos: Projeto[] | undefined): boolean {
  return Boolean(projetos?.some((p) => STATUS_ATIVOS.has(p.status) || p.analise_pedida));
}

export function useProjetos() {
  return useQuery({
    queryKey: PROJETOS_KEY,
    queryFn: projetosApi.listarProjetos,
    refetchInterval: (query) => (temProjetoAtivo(query.state.data) ? POLL_ATIVO_MS : POLL_IDLE_MS),
    staleTime: 5_000,
  });
}

export function useCriarProjeto() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: CriarProjetoRequest) => projetosApi.criarProjeto(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: PROJETOS_KEY }),
  });
}

export function useRemoverProjeto() {
  const qc = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (id: string) => projetosApi.removerProjeto(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: PROJETOS_KEY }),
    onError: (erro) => notify(mensagemErro(erro, 'Não deu para remover o projeto.'), { tone: 'error' }),
  });
}

export function useLimparArquivos() {
  const qc = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    // O backend preserva sozinho o bruto dos Fires com shorts pendentes; a tela
    // não pergunta mais nada, só manda limpar.
    mutationFn: ({ id }: LimparArquivosArgs) => projetosApi.limparArquivosProjeto(id),
    // Aqui, e não no card: limpa, a live sai do filtro "Não limpos" e o card some com o aviso.
    onSuccess: (resultado) => {
      // A passagem que ficou sem vídeo não volta: esse aviso espera ser lido.
      const espera = resultado.passagens_sem_video ? { duracaoMs: null } : {};
      notify(mensagemDaLimpeza(resultado), { tone: 'success', ...espera });
      return qc.invalidateQueries({ queryKey: PROJETOS_KEY });
    },
    onError: (erro) => notify(mensagemErro(erro, 'Não deu para limpar a live.'), { tone: 'error' }),
  });
}

export function useRebaixarVideo() {
  const qc = useQueryClient();
  return useMutation({
    // D-527: a volta da limpeza. O download roda em background; o card se
    // atualiza pelo polling da lista, como o resto do workspace.
    mutationFn: (id: string) => projetosApi.rebaixarVideoProjeto(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: PROJETOS_KEY }),
  });
}

export function useReiniciarLive(projetoId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationKey: pedidosQueTranscrevemKey(projetoId),
    // D-1308: o backend decide de onde recomeçar; o card segue pelo polling da lista.
    mutationFn: (id: string) => projetosApi.reiniciarLive(id),
    // A tela da live lê o projeto por outra chave: sem ela, a falha seguiria na tela.
    onSuccess: (resposta, id) => {
      if (resposta.etapa === 'analisar') marcarAnaliseRetomada(id);
      void qc.invalidateQueries({ queryKey: projetoKey(id) });
      return qc.invalidateQueries({ queryKey: PROJETOS_KEY });
    },
  });
}

export interface LimparArquivosArgs {
  id: string;
}

export function useReiniciarFalhados() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => projetosApi.reiniciarDownloadsFalhados(),
    onSuccess: () => qc.invalidateQueries({ queryKey: PROJETOS_KEY }),
  });
}

// ─── Domain helpers ────────────────────────────────────────────────

/**
 * Espelha frontend/src/app/pages/projetos/projetos.component.ts:252-254 (estaFinalizado).
 * Um projeto está "Pronto pro YouTube" quando todos os cortes propostos foram publicados.
 */
export function estaProntoPraYoutube(p: Projeto): boolean {
  return p.total_cortes > 0 && p.total_publicados === p.total_cortes;
}

export function temFalhados(projetos: Projeto[]): boolean {
  return projetos.some((p) => p.status === 'erro');
}
