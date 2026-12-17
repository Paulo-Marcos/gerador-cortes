import { ErroDaApi } from '@/shared/api/problem';

/** D-1204: o que o operador lê quando o backend não responde, e o que ele pode fazer. */
export const SEM_BACKEND = 'O app não conseguiu falar com o backend. Confira se ele está rodando.';

// O `fetch` que nem chega ao servidor vira um TypeError em inglês, um texto por navegador
// (Chrome/Edge, Firefox, Safari). Outro TypeError é erro de código e segue com a mensagem dele.
const FALHA_DE_REDE = /failed to fetch|networkerror|load failed/i;

/** A frase que o backend escreveu no `detail`, ou `null` se o corpo não traz uma (D-1297). */
export function fraseDoCorpo(corpo: string): string | null {
  let detail: unknown;
  try {
    detail = (JSON.parse(corpo) as { detail?: unknown } | null)?.detail;
  } catch {
    return null; // corpo vazio ou página de erro em HTML
  }
  if (Array.isArray(detail)) {
    // A lista de validação do FastAPI: [{"msg": "..."}].
    const frases = detail
      .map((item) => (item as { msg?: unknown } | null)?.msg)
      .filter((msg): msg is string => typeof msg === 'string');
    return frases.join('; ') || null;
  }
  // Objeto: o robô de publicação escreve em `mensagem`; o render já em andamento, em `message`.
  const objeto = detail as { mensagem?: unknown; message?: unknown } | null;
  const frase = typeof detail === 'string' ? detail : (objeto?.mensagem ?? objeto?.message);
  return typeof frase === 'string' && frase ? frase : null;
}

/** O texto de um erro para a tela, ou `alternativa` quando não é um `Error` (D-730). */
export function mensagemErro(erro: unknown, alternativa: string): string {
  if (erro instanceof TypeError && FALHA_DE_REDE.test(erro.message)) return SEM_BACKEND;
  if (erro instanceof ErroDaApi) {
    return fraseDoCorpo(erro.corpo) ?? `O backend respondeu com erro (${erro.status}).`;
  }
  return erro instanceof Error ? erro.message : alternativa;
}
