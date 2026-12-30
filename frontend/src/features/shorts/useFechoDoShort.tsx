// D-585: o fecho de um short — post e capa.
//
// O post e a capa eram dois botões que só existiam depois do render, e o operador sempre
// queria os dois. O texto passou a se escrever sozinho enquanto o short renderiza, sem
// pedir licença: discordar é editar, não autorizar antes.
//
// Quem manda escrever é o servidor, no render final (RN-91), e não esta tela: há vários
// botões de renderizar, e a regra copiada em um deles faltava nos outros. Aqui fica só o
// que é da tela: abrir o post e a capa para revisar.
import { useCallback, useState } from 'react';
import { CapaModal } from './CapaModal';
import { PostModal } from './PostModal';
import type { ShortIdentificado } from './shortsApi';

/** Em que ponto do fecho o short está. */
export type EtapaDoFecho = 'nenhuma' | 'post' | 'capa';

export interface FechoDoShort {
  etapa: EtapaDoFecho;
  /** Abre o post para revisar — o clique no botão do painel. */
  abrirPost: () => void;
  /** Abre a capa — idem. */
  abrirCapa: () => void;
  /** Os dois modais, prontos para o componente pendurar no JSX. */
  modais: React.ReactNode;
}

export function useFechoDoShort(short: ShortIdentificado): FechoDoShort {
  const [etapa, setEtapa] = useState<EtapaDoFecho>('nenhuma');

  const abrirPost = useCallback(() => setEtapa('post'), []);
  const abrirCapa = useCallback(() => setEtapa('capa'), []);
  const fechar = useCallback(() => setEtapa('nenhuma'), []);

  const modais = (
    <>
      <PostModal open={etapa === 'post'} onClose={fechar} short={short} />
      <CapaModal open={etapa === 'capa'} onClose={fechar} short={short} onEscreverTitulo={abrirPost} />
    </>
  );

  return { etapa, abrirPost, abrirCapa, modais };
}
