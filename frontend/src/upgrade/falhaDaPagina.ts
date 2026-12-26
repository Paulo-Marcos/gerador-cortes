// Por que uma página não abriu, e quando recarregar sozinho resolve.
//
// Cada página é um arquivo à parte, com o hash do conteúdo no nome. Na PROD, o app se recompila no
// início que vem depois de um pull, e o build novo apaga os arquivos do antigo. A janela que ficou
// aberta ainda pede os nomes velhos: a primeira visita a cada página dá 404. O navegador usa a
// mesma mensagem com o servidor parado, então quem diz o que houve é a página de entrada servida
// agora: se ela aponta para outro arquivo de entrada, o app foi atualizado.

export type CausaDaFalha = 'atualizado' | 'sem-resposta' | 'nao-carregou';

const CHAVE_DA_RECARGA = 'cc-recarregado-para';
const PRAZO_MS = 5_000;

// Chrome/Edge, Firefox, Safari e o Vite (o CSS de uma página).
const FALHA_DE_CARGA =
  /dynamically imported module|importing a module script failed|unable to preload css/i;

export function ehFalhaDeCarga(erro: unknown): boolean {
  return FALHA_DE_CARGA.test(String(erro));
}

/** O arquivo de entrada desta janela: é ele que identifica a versão aberta. */
function entradaAberta(): string | null {
  return document.querySelector('script[type="module"][src]')?.getAttribute('src') ?? null;
}

/** O HTML da página de entrada, como o servidor a entrega agora; `null` se ele não responde. */
async function paginaDeEntrada(): Promise<string | null> {
  try {
    const resposta = await fetch('/', { cache: 'no-store', signal: AbortSignal.timeout(PRAZO_MS) });
    return resposta.ok ? await resposta.text() : null;
  } catch {
    return null;
  }
}

function entradaServida(html: string): string | null {
  return /<script type="module"[^>]*\ssrc="([^"]+)"/.exec(html)?.[1] ?? null;
}

/**
 * Uma recarga automática por versão nova. Sem prazo para vencer: a próxima atualização tem outra
 * entrada, e é isso que solta a trava. Sem onde guardar, não recarrega, para não entrar em laço.
 */
function reservarRecarga(entrada: string): boolean {
  try {
    if (sessionStorage.getItem(CHAVE_DA_RECARGA) === entrada) return false;
    sessionStorage.setItem(CHAVE_DA_RECARGA, entrada);
    return true;
  } catch {
    return false;
  }
}

/**
 * Diz por que a página não carregou e, se foi atualização, recarrega no endereço pedido.
 *
 * A edição não salva já foi resolvida antes de chegar aqui: as páginas seguram a saída até gravar.
 * O que uma recarga ainda perderia são os pedidos em voo (`emAndamento`): com algum, a escolha é do
 * operador.
 */
export async function lerFalhaDeCarga(
  emAndamento: () => number,
  aindaNaTela: () => boolean = () => true,
): Promise<CausaDaFalha> {
  const html = await paginaDeEntrada();
  if (html === null) return 'sem-resposta';
  const nova = entradaServida(html);
  if (!nova || nova === entradaAberta()) return 'nao-carregou';
  if (aindaNaTela() && emAndamento() === 0 && reservarRecarga(nova)) window.location.reload();
  return 'atualizado';
}

/** Com o app parado, recarregar trocaria esta tela pela de erro do navegador, sem volta. */
export async function recarregarSeResponder(): Promise<boolean> {
  if ((await paginaDeEntrada()) === null) return false;
  window.location.reload();
  return true;
}

export function detalheDaFalha(erro: unknown): string {
  // Aqui o erro vai cru de propósito: é para copiar e investigar, não para ler na tela.
  const texto = (erro instanceof Error && erro.stack) || String(erro);
  return `Endereço: ${window.location.href}\nVersão aberta: ${entradaAberta() ?? 'desconhecida'}\n\n${texto}`;
}
