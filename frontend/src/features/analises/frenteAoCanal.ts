// RN-68: a comparação de cada vídeo com o canal, em palavras. Os números, a mediana e a
// base vêm do backend; aqui só se escolhe a frase, que descreve e não explica o porquê.
import type { ComparacaoComOCanal, FrenteAoCanal, VideoFrenteAoCanal } from './api';

const decimal = (n: number) => n.toLocaleString('pt-BR', { maximumFractionDigits: 1 });

export const porcento = (n: number) => `${decimal(n)}%`;

/** "2026-12-21" vira "21/12/26": a lista atravessa anos. */
export function diaMesAno(iso: string): string {
  const [ano, mes, dia] = iso.slice(0, 10).split('-');
  return `${dia}/${mes}/${ano.slice(2)}`;
}

export function falarDaDiferenca(c: ComparacaoComOCanal, unidade: '%' | 'pontos'): string | null {
  if (c.diferenca === null) return null;
  if (c.diferenca === 0) return 'igual ao normal';
  const tamanho = Math.abs(c.diferenca);
  const quanto = unidade === '%' ? porcento(tamanho) : `${decimal(tamanho)} ${tamanho === 1 ? 'ponto' : 'pontos'}`;
  return `${quanto} ${c.diferenca > 0 ? 'acima' : 'abaixo'} do normal`;
}

export function falarDaBase(c: ComparacaoComOCanal, mostrar: (n: number) => string, quais = ''): string {
  if (c.mediana === null) {
    const medidos = c.faltam === 1 ? 'falta 1 vídeo medido' : `faltam ${c.faltam} vídeos medidos`;
    return `Ainda sem base: ${medidos}${quais && ` ${quais},`} de antes dele.`;
  }
  const desde = c.base_desde ? ` desde ${diaMesAno(c.base_desde)}` : '';
  return `normal: ${mostrar(c.mediana)} · ${c.base} vídeos${desde}`;
}

/** Por que o vídeo ainda não tem comparação; `null` para o que já foi medido. */
export function falarDaEspera(video: VideoFrenteAoCanal): string | null {
  switch (video.estado) {
    case 'medido':
      return null;
    case 'na_fila':
      return 'Já completou 28 dias; espera a vez de ser medido.';
    case 'falhou':
      return video.tenta_de_novo_em
        ? `O YouTube não devolveu os números. Nova tentativa a partir de ${diaMesAno(video.tenta_de_novo_em)}.`
        : 'O YouTube não devolveu os números, e o app parou de tentar.';
  }
}

/** Os que estão no ar há menos de 28 dias ficam fora da lista e da conta. */
export function falarDosNovos({ em_curso, proximo_fecha_em }: FrenteAoCanal): string | null {
  if (em_curso === 0 || !proximo_fecha_em) return null;
  const quantos = em_curso === 1 ? '1 vídeo ainda não completou' : `${em_curso} vídeos ainda não completaram`;
  return `${quantos} 28 dias e fica${em_curso === 1 ? '' : 'm'} fora da conta; o próximo completa em ${diaMesAno(proximo_fecha_em)}.`;
}

/** Enquanto houver vídeo antigo por medir, a mediana ainda pode mudar. */
export function falarDoAndamento({ medidos, na_fila }: FrenteAoCanal): string {
  const total = medidos + na_fila;
  if (total === 0) return 'Nenhum vídeo medido ainda.';
  if (na_fila === 0) return medidos === 1 ? '1 vídeo medido.' : `${medidos} vídeos medidos.`;
  return `${medidos} de ${total} vídeos medidos. O app mede um grupo por dia, ou a cada vez que abre; até terminar, o normal ainda pode mudar.`;
}

/** O vídeo que não saiu pelo app não diz se é short: a duração decide, e a tela conta. */
export function falarDoPalpite({ tipo_pela_duracao: n }: FrenteAoCanal): string | null {
  if (n === 0) return null;
  const quem = n === 1 ? '1 não saiu por este app: o tipo dele' : `${n} não saíram por este app: o tipo deles`;
  return `${quem} foi decidido pela duração (até 3 minutos, short).`;
}
