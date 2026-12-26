import type { AssuntoDaLive, MapaDeAssuntos } from '../api/assuntos';

/** O assunto do ponto em que o player está. No fim exato da live, ainda é o último. */
export function assuntoDoMomento(assuntos: readonly AssuntoDaLive[], tempo: number): AssuntoDaLive | undefined {
  return assuntos.filter((assunto) => assunto.inicio_seg <= tempo).at(-1) ?? assuntos[0];
}

/** Quantos assuntos há: o intervalo sem fala aparece na lista, mas não é um deles. */
export const quantosAssuntos = (assuntos: readonly AssuntoDaLive[]) =>
  assuntos.filter((assunto) => !assunto.sem_fala).length;

/** "45 s", "12 min", "1 h 05": o que basta para julgar o tamanho de um assunto. */
export function duracaoDoAssunto({ inicio_seg, fim_seg }: Pick<AssuntoDaLive, 'inicio_seg' | 'fim_seg'>): string {
  const segundos = Math.round(fim_seg - inicio_seg);
  if (segundos < 60) return `${segundos} s`;
  const minutos = Math.round(segundos / 60);
  if (minutos < 60) return `${minutos} min`;
  return `${Math.floor(minutos / 60)} h ${String(minutos % 60).padStart(2, '0')}`;
}

/** O mapa pode aparecer sem gesto nenhum nesta tela? Então ela segue perguntando. */
export const mapaACaminho = (mapa: MapaDeAssuntos | undefined) =>
  mapa?.situacao === 'gerando' || mapa?.situacao === 'na_fila';
