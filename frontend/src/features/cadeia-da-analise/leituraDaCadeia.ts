import type { EtapaDaCadeia, SituacaoDaCadeia } from './api';

const NOME: Record<EtapaDaCadeia['etapa'], string> = {
  claude: 'Claude',
  gemini: 'Gemini',
  trechos: 'Trechos',
};

/** O nome da etapa; os trechos em andamento dizem em que corte estão. */
export function nomeDaEtapa(etapa: EtapaDaCadeia, cadeia: SituacaoDaCadeia): string {
  if (etapa.etapa !== 'trechos' || etapa.situacao !== 'rodando' || cadeia.trechos_total === 0) {
    return NOME[etapa.etapa];
  }
  const corteDaVez = Math.min(cadeia.trechos_feitos + 1, cadeia.trechos_total);
  return `Trechos do corte ${corteDaVez} de ${cadeia.trechos_total}`;
}

export function tituloDaCadeia(cadeia: SituacaoDaCadeia): string {
  if (cadeia.aguardando_a_vez) return 'Na fila para a análise';
  if (cadeia.em_curso) return 'Analisando a live';
  return 'A análise ficou incompleta';
}

export function detalheDaCadeia(cadeia: SituacaoDaCadeia): string | null {
  if (cadeia.aguardando_a_vez) return 'começa sozinha quando a live da frente terminar';
  if (cadeia.em_curso) return 'pode fechar a tela: segue sozinha até os trechos';
  return null;
}

export const falhasDaCadeia = (cadeia: SituacaoDaCadeia) =>
  cadeia.etapas.filter((e) => e.situacao === 'falhou');

/** Há algo a mostrar? A cadeia completa some; a que espera o download também, porque a
 * barra dele já está na tela. */
export function cadeiaVisivel(cadeia: SituacaoDaCadeia | undefined): cadeia is SituacaoDaCadeia {
  return Boolean(cadeia && (cadeia.em_curso || cadeia.pode_repetir));
}

/** Ainda pode mudar sem gesto nenhum nesta tela? A IA que falhou espera o operador; os
 * trechos que falharam podem estar saindo pelo lote de todos os cortes, que não avisa o fim. */
export function cadeiaPodeAndar(cadeia: SituacaoDaCadeia | undefined): boolean {
  return Boolean(
    cadeia &&
      (cadeia.em_curso ||
        cadeia.etapas.some(
          (e) => e.situacao === 'pendente' || (e.etapa === 'trechos' && e.situacao === 'falhou'),
        )),
  );
}

/** Muda quando há corte ou trecho novo no banco: é a hora de reler a lista. */
export function marcoDaCadeia(cadeia: SituacaoDaCadeia | undefined): string {
  if (!cadeia) return '';
  const etapas = cadeia.etapas.map((e) => `${e.etapa}:${e.situacao}`).join(' ');
  return `${etapas} ${cadeia.trechos_feitos}`;
}
