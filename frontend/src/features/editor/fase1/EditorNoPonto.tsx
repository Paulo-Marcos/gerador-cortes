import { useEffect, useRef, type ComponentProps } from 'react';
import { useSearchParams } from 'react-router-dom';
import { pontoPedido } from '../avaliacao/pontoDoMotivo';
import { EditorComPartes } from './EditorComPartes';
import { PontoInicialDoVideo } from './pontoInicial';

/**
 * D-1344: a bancada aberta no ponto que a Pós pediu no endereço (`?ponto=`). Com `pergunta=som`,
 * a coluna também desce até a pergunta do som, a última, onde se acerta a webcam (RN-56).
 */
export function EditorNoPonto(props: ComponentProps<typeof EditorComPartes>) {
  const [busca] = useSearchParams();
  const bancada = useRef<HTMLDivElement>(null);
  const noSom = busca.get('pergunta') === 'som';
  useEffect(() => {
    if (noSom) bancada.current?.querySelector('[aria-label="Pergunta sobre o som"]')?.scrollIntoView({ block: 'start' });
  }, [noSom]);
  return (
    <PontoInicialDoVideo value={pontoPedido(busca)}>
      <div ref={bancada} className="contents">
        <EditorComPartes {...props} />
      </div>
    </PontoInicialDoVideo>
  );
}
