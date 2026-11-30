import { isValidElement, type ReactElement, type ReactNode } from 'react';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { assentar, montar } from './domMinimo';

// D-1236/D-1237 · A tela de verdade, num roteador de verdade, sem DOM: a sonda chama a tela
// como função (os hooks, a URL e o voltar rodam de fato), guarda o que ela devolveu e não
// desenha nada. O teste lê e aperta os elementos dessa árvore. Só enxerga o que a própria
// tela escreve; componente filho não é executado.

export type Props = Record<string, unknown> & { children?: ReactNode };

/** Todo elemento da árvore, em ordem de leitura. */
export function elementos(no: ReactNode, achados: ReactElement<Props>[] = []): ReactElement<Props>[] {
  if (Array.isArray(no)) no.forEach((filho) => elementos(filho, achados));
  else if (isValidElement<Props>(no)) {
    achados.push(no);
    elementos(no.props.children, achados);
  }
  return achados;
}

export const dosTipo = (arvore: ReactNode, tipo: unknown) => elementos(arvore).filter((e) => e.type === tipo);

/** O texto que o elemento escreve (só o que está na própria árvore). */
export function textoDe(no: ReactNode): string {
  if (Array.isArray(no)) return no.map(textoDe).join('');
  if (isValidElement<Props>(no)) return textoDe(no.props.children);
  return typeof no === 'string' || typeof no === 'number' ? String(no) : '';
}

export interface OpcoesDaTela {
  /** O caminho da rota, quando a tela lê `useParams`. */
  caminho?: string;
  /** O `localStorage` do navegador: o objeto passado é lido e escrito. */
  guardado?: Record<string, string>;
  /** O que o histórico do navegador tinha antes (para o voltar). */
  antes?: string[];
}

export async function abrirTela(
  entrada: string | { pathname: string; search?: string; key?: string; state?: unknown },
  tela: () => ReactNode,
  { caminho = '*', guardado = {}, antes = [] }: OpcoesDaTela = {},
) {
  let arvore: ReactNode = null;
  function Sonda() {
    arvore = tela();
    return null;
  }
  const entradas = [...antes, entrada];
  const roteador = createMemoryRouter([{ path: caminho, element: <Sonda /> }, { path: '*', element: null }], {
    initialEntries: entradas,
    initialIndex: entradas.length - 1,
  });
  const montagem = montar(<RouterProvider router={roteador} />, guardado);
  await assentar();
  return {
    arvore: () => arvore,
    roteador,
    limpar: montagem.limpar,
    url: () => roteador.state.location.pathname + roteador.state.location.search,
    /** Faz o gesto e espera a tela redesenhar. */
    fazer: async (gesto: () => unknown) => {
      await gesto();
      await assentar();
    },
    ir: async (destino: string | number) => {
      await (typeof destino === 'number' ? roteador.navigate(destino) : roteador.navigate(destino));
      await assentar();
    },
  };
}
