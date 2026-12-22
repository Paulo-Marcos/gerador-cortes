// RN-55: os erros do robô de publicação no vocabulário da tela. A categoria e a contagem
// são do backend; aqui só se escolhem as palavras.
import type { CategoriaDoErro, SemanaDeErros } from './api';

interface FalaDaCategoria {
  nome: string;
  /** O que a categoria quer dizer, e de quem é a vez. */
  explicacao: string;
}

export const CATEGORIAS: Record<CategoriaDoErro, FalaDaCategoria> = {
  pagina_mudou: {
    nome: 'Página mudou',
    explicacao: 'O robô não achou um botão ou campo da rede. O conserto é no app.',
  },
  navegador: {
    nome: 'Navegador',
    explicacao: 'O navegador do robô não abriu, nem na segunda tentativa, ou fechou no meio do envio.',
  },
  login: {
    nome: 'Login',
    explicacao: 'Sem login na rede, ou com a conta de outro canal. Entre na conta certa na janela do robô.',
  },
  api: { nome: 'API', explicacao: 'O Instagram recusou o envio pela API, ou a conexão caiu.' },
  outro: { nome: 'Outro', explicacao: 'Não casa com as outras categorias. A mensagem diz o que houve.' },
  sem_categoria: {
    nome: 'Sem categoria',
    explicacao: 'Erro de antes de o app guardar a categoria.',
  },
};

const ORDEM = Object.keys(CATEGORIAS) as CategoriaDoErro[];

/** As colunas da tabela. "Sem categoria" só existe enquanto houver erro antigo na janela. */
export function categoriasNaTabela(semanas: readonly SemanaDeErros[]): CategoriaDoErro[] {
  return ORDEM.filter((c) => c !== 'sem_categoria' || semanas.some((s) => contar(s, c) > 0));
}

export function contar(semana: SemanaDeErros, categoria: CategoriaDoErro): number {
  return semana.por_categoria[categoria] ?? 0;
}

/** "2026-12-21" vira "21/12"; o dia já vem no fuso do operador. */
export function diaEMes(iso: string): string {
  const [, mes, dia] = iso.slice(0, 10).split('-');
  return `${dia}/${mes}`;
}

function contarErros(n: number): string {
  return n === 1 ? '1 erro' : `${n} erros`;
}

/** A linha que resume a semana atual sem precisar abrir o quadro. */
export function resumirSemana(semana: SemanaDeErros): string {
  const partes = ORDEM.filter((c) => contar(semana, c) > 0).map(
    (c) => `${CATEGORIAS[c].nome.toLocaleLowerCase('pt-BR').replace('api', 'API')} ${contar(semana, c)}`,
  );
  const total = semana.total === 0 ? 'nenhum erro' : contarErros(semana.total);
  return `Nesta semana: ${[total, ...partes].join(' · ')}`;
}
