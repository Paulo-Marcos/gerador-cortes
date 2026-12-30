// RN-91: o render final manda a IA escrever o post, no servidor. Quando o texto chega, o
// short troca de nome ("Trecho manual #3" vira o título) e a capa deixa de estar travada:
// quem mostra essas coisas relê.
import type { QueryClient } from '@tanstack/react-query';
import { relerAvisoDaCapa } from './releituraDaCapa';
import { shortsApi, type PostDoShortApi } from './shortsApi';

/** D-565 (onda 3): o texto de publicacao de UM short. */
export const postDoShortKey = (shortId: string) => ['shorts', 'post', shortId] as const;

function relerONomeDoShort(qc: QueryClient, shortId: string) {
  // As listas que mostram o nome são as mesmas que mostram o aviso da capa.
  relerAvisoDaCapa(qc);
  void qc.invalidateQueries({ queryKey: ['shorts', 'capa', 'prompt', shortId] });
  void qc.invalidateQueries({ queryKey: ['shorts', 'publicacao', shortId] });
}

/** Lê o post; se a escrita que corria no servidor acabou, relê também quem mostra o nome. */
export async function lerPost(qc: QueryClient, shortId: string): Promise<PostDoShortApi> {
  const antes = qc.getQueryData<PostDoShortApi>(postDoShortKey(shortId));
  const post = await shortsApi.obterPost(shortId);
  if (antes?.escrevendo && !post.escrevendo) relerONomeDoShort(qc, shortId);
  return post;
}

/** O post que a tela acabou de gravar entra no cache na hora. */
export function guardarPost(qc: QueryClient, shortId: string, post: PostDoShortApi) {
  qc.setQueryData(postDoShortKey(shortId), post);
  relerONomeDoShort(qc, shortId);
}
