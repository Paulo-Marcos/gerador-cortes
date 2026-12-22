// RN-51: sem capa, o vídeo não vai ao YouTube nem ao TikTok, a não ser que o
// operador escolha "Publicar sem capa". A regra é do backend; aqui a tela reconhece a
// recusa e manda a escolha.
import { ErroDaApi } from '@/shared/api';

/** O custo de ficar sem capa, dito igual nas telas do short (em Prontos, na forma curta que cabe no cartão). */
export const CUSTO_DE_FICAR_SEM_CAPA = 'não vai ao YouTube nem ao TikTok sem você confirmar';

/** Os destinos que a trava cobre num lote. O Instagram fica fora. */
const TRAVADOS = ['youtube_shorts', 'tiktok', 'tiktok_horizontal'];

export function travaSemCapa(plataformas: readonly string[]): boolean {
  return plataformas.some((p) => TRAVADOS.includes(p));
}

/** O envio foi recusado só porque falta a capa: dá para oferecer o "Publicar sem capa". */
export function recusadoSemCapa(erro: unknown): boolean {
  return erro instanceof ErroDaApi && erro.codigo === 'sem_capa';
}

/** A escolha só viaja quando existe; sem ela o backend assume que a trava vale. */
export function comEscolhaDeCapa<T extends object>(corpo: T, semCapa = false) {
  return { ...corpo, ...(semCapa ? { sem_capa: true } : {}) } as T & { sem_capa: boolean };
}
