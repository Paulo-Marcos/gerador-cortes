import { api, dados, type Schema } from '@/shared/api';

// RN-93: o vídeo resumo da live. A IA monta o roteiro; quem gera o vídeo é o operador.

export type ResumoDaLive = Schema<'ResumoDaLiveResponse'>;
export type PedidoDeResumo = Schema<'PedidoDeResumo'>;

const daLive = (projetoId: string) => ({ params: { path: { projeto_id: projetoId } } });

export const resumoApi = {
  ler: (projetoId: string) => dados(api.GET('/api/projetos/{projeto_id}/resumo-da-live', daLive(projetoId))),
  montar: (projetoId: string, pedido: PedidoDeResumo) =>
    dados(api.POST('/api/projetos/{projeto_id}/resumo-da-live', { ...daLive(projetoId), body: pedido })),
};

const GERANDO_MS = 3_000;
const IMPEDIDO_MS = 15_000;

/** De quanto em quanto reler: o roteiro sai, e o impedimento some, sem gesto que avise a tela. */
export function relerEm(resumo: ResumoDaLive | undefined): number | false {
  if (resumo?.gerando) return GERANDO_MS;
  return resumo?.impedimento ? IMPEDIDO_MS : false;
}

/** O que está errado na duração digitada, ou nada. */
export function erroDaDuracao(min: string, max: string, limites: Pick<ResumoDaLive, 'menor_duracao' | 'maior_duracao'>): string {
  const [de, ate] = [Number(min), Number(max)];
  if (!Number.isInteger(de) || !Number.isInteger(ate)) return 'Use minutos inteiros.';
  if (de < limites.menor_duracao || ate > limites.maior_duracao) {
    return `Escolha de ${limites.menor_duracao} a ${limites.maior_duracao} minutos.`;
  }
  return de < ate ? '' : 'O máximo precisa ser maior que o mínimo.';
}
