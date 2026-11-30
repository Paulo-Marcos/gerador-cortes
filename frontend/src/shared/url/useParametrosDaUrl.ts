// D-1202 (DIRECAO §8.2: "filtro, aba, ordenação e corte aberto" na URL). A tela não guarda
// cópia: lê o estado da URL a cada render e grava nela. É o que faz recarregar, colar o
// link e o voltar do navegador caírem no mesmo lugar.
import { useRef } from 'react';
import { useSearchParams } from 'react-router-dom';

/** Nome → valor novo. `null` ou vazio é "o padrão da tela" e sai da URL. */
export type MudancasNaUrl = Record<string, string | null>;

/** D-1236: o `state` da URL que a própria tela escreveu. Toda gravação troca a chave da
 *  navegação; sem a marca, quem reage a "cheguei aqui" (o foco da linha por `?corte=`)
 *  tomaria cada letra digitada por uma chegada nova. */
export const ESCRITA_DA_TELA = { escritaDaTela: true } as const;

export function foiEscritaDaTela(estadoDaNavegacao: unknown): boolean {
  return Boolean((estadoDaNavegacao as Partial<typeof ESCRITA_DA_TELA> | null)?.escritaDaTela);
}

export interface OpcoesDaGravacao {
  /** Campo de texto: troca o passo atual (o voltar não passa letra por letra) e grava na hora. */
  digitando?: boolean;
  /** A tela reage à chegada: marca esta gravação como dela (ver `ESCRITA_DA_TELA`). */
  semNovaChegada?: boolean;
}

export function useParametrosDaUrl() {
  const [parametros, setParametros] = useSearchParams();
  // O último pedido e a URL de onde partiu: vale até a tela redesenhar com outra.
  const pedido = useRef<{ de: URLSearchParams; para: string } | null>(null);

  /** Quem muda dois nomes passa os dois juntos: duas gravações seguidas partiriam da mesma URL. */
  const gravar = (mudancas: MudancasNaUrl, { digitando = false, semNovaChegada = false }: OpcoesDaGravacao = {}) => {
    const proximo = new URLSearchParams(parametros);
    for (const [nome, valor] of Object.entries(mudancas)) {
      if (valor) proximo.set(nome, valor);
      else proximo.delete(nome);
    }
    const para = proximo.toString();
    if (para === parametros.toString()) return;
    // A aba do Radix chama no clique e de novo no foco, antes do redesenho: sem isto o
    // histórico ganha o passo repetido e o primeiro "voltar" parece não fazer nada.
    if (pedido.current?.de === parametros && pedido.current.para === para) return;
    pedido.current = { de: parametros, para };
    // `flushSync` só no texto: o campo controlado precisa do valor no mesmo evento, senão o
    // cursor pula. Nos outros gestos ele não cabe: a lista do Radix chama de dentro do React.
    const marca = semNovaChegada ? { state: ESCRITA_DA_TELA } : {};
    setParametros(proximo, { replace: digitando, flushSync: digitando, ...marca });
  };

  return [parametros, gravar] as const;
}

/** O valor da URL quando a tela o conhece; senão, o padrão dela. */
export function umDe<T extends string>(valor: string | null, aceitos: readonly T[], padrao: T): T {
  return aceitos.find((aceito) => aceito === valor) ?? padrao;
}
