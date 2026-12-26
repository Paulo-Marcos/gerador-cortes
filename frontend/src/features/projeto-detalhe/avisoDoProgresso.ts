// O que a faixa de progresso da live diz (D-1286).
//
// A barra "Transcrevendo" deixou de ser só a legenda do YouTube chegando: quando
// ela falta, vem sem fala ou é bloqueada, o áudio é transcrito no computador
// (RN-49), o que leva dezenas de minutos e baixa o modelo de voz na primeira vez.
// Sem o motivo, a barra parada parece travamento.
import type { ProgressoUpdate, TranscricaoRefeitaResponse } from '@/types/models';

type ProgressoEmCurso = Extract<ProgressoUpdate, { status: 'baixando' | 'transcrevendo' }>;

export function textosDoProgresso(progresso: ProgressoEmCurso, montado = false): { titulo: string; detalhe?: string } {
  if (progresso.status === 'baixando' && montado) {
    // "Montando o vídeo" já é o título; o detalhe é só o que foge dele, como a fila.
    return { titulo: 'Montando o vídeo', detalhe: progresso.mensagem === 'Montando o vídeo' ? undefined : progresso.mensagem };
  }
  if (progresso.status === 'baixando') return { titulo: 'Baixando vídeo' };
  return { titulo: 'Transcrevendo', detalhe: progresso.mensagem };
}

/** O aviso do "Refazer transcrição": o resultado, ou que a transcrição seguiu no computador. */
export function avisoDoRefazerTranscricao(resposta: TranscricaoRefeitaResponse): string {
  if (resposta.transcrevendo_no_computador) return resposta.message;
  return `Transcrição baixada de novo. ${resposta.total_cortes_sincronizados} cortes ressincronizados.`;
}
