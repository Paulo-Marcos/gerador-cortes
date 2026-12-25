import type { Projeto } from '@/types/models';

// O "Reiniciar" que retoma pela análise responde antes de a IA começar. Nesse caminho a live
// passa por `pronto` duas vezes sem ter acabado: logo antes de a análise começar e, se ela
// falha, logo antes do `erro` (o backend devolve o status anterior e só então grava a falha).
// Quem lesse `pronto` ali pararia de seguir a live e ofereceria uma segunda análise.

/** Bem mais que a passagem, que dura milissegundos, e que o intervalo entre duas leituras. */
export const PASSAGEM_POR_PRONTO_MS = 10_000;

/** Por live retomada, o último instante em que se soube que a análise estava em curso. */
const retomadas = new Map<string, number>();

export function marcarAnaliseRetomada(projetoId: string): void {
  retomadas.set(projetoId, Date.now());
}

/** O projeto como a tela deve lê-lo: na passagem por `pronto`, ele segue em análise. */
export function lerNaRetomada<P extends Pick<Projeto, 'id' | 'status'>>(projeto: P): P {
  const visto = retomadas.get(projeto.id);
  if (visto === undefined) return projeto;
  if (projeto.status === 'analisando') {
    retomadas.set(projeto.id, Date.now());
    return projeto;
  }
  if (projeto.status === 'pronto' && Date.now() - visto < PASSAGEM_POR_PRONTO_MS)
    return { ...projeto, status: 'analisando' };
  retomadas.delete(projeto.id);
  return projeto;
}
