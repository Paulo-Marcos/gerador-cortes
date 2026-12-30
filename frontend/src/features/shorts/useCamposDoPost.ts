import { useEffect, useRef, useState } from 'react';
import { textoDasHashtags } from './postDoShort';
import type { PostDoShortApi } from './shortsApi';

export interface CamposDoPost {
  titulo: string;
  descricao: string;
  tags: string;
}

const VAZIO: CamposDoPost = { titulo: '', descricao: '', tags: '' };

const camposDe = (post: Pick<PostDoShortApi, 'titulo' | 'descricao' | 'hashtags'>): CamposDoPost => ({
  titulo: post.titulo,
  descricao: post.descricao,
  tags: textoDasHashtags(post.hashtags),
});

/**
 * O que os campos mostram quando chega uma leitura nova do servidor.
 *
 * O texto do render chega sozinho, com o modal aberto (RN-91): ele entra nos campos que
 * ninguém tocou, e nunca por cima do que o operador está digitando.
 */
export function camposDepoisDaLeitura(naTela: CamposDoPost, antes: CamposDoPost | null, lidos: CamposDoPost) {
  const digitou =
    antes !== null &&
    (naTela.titulo !== antes.titulo || naTela.descricao !== antes.descricao || naTela.tags !== antes.tags);
  return digitou ? naTela : lidos;
}

/** Os campos do modal do post, abastecidos pelo que está gravado. */
export function useCamposDoPost(aberto: boolean, post: PostDoShortApi | undefined) {
  const [campos, setCampos] = useState(VAZIO);
  const lidosAntes = useRef<CamposDoPost | null>(null);

  // Fechado, o que foi digitado e não gravado se descarta: a próxima abertura parte do servidor.
  useEffect(() => {
    if (!aberto) lidosAntes.current = null;
  }, [aberto]);

  useEffect(() => {
    if (!aberto || !post) return;
    const lidos = camposDe(post);
    const antes = lidosAntes.current;
    lidosAntes.current = lidos;
    setCampos((naTela) => camposDepoisDaLeitura(naTela, antes, lidos));
  }, [aberto, post]);

  return {
    campos,
    mudar: (parte: Partial<CamposDoPost>) => setCampos((naTela) => ({ ...naTela, ...parte })),
    /** O texto que o operador PEDIU substitui o que estava nos campos. */
    aceitar: (novo: PostDoShortApi) => {
      lidosAntes.current = camposDe(novo);
      setCampos(lidosAntes.current);
    },
  };
}
