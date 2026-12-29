import type { ComponentProps } from 'react';
import { useSearchParams } from 'react-router-dom';
import { pontoPedido } from '../avaliacao/pontoDoMotivo';
import { EditorComPartes } from './EditorComPartes';
import { PontoInicialDoVideo } from './pontoInicial';

/** D-1344: a bancada aberta no ponto que a Pós pediu no endereço (`?ponto=`). */
export function EditorNoPonto(props: ComponentProps<typeof EditorComPartes>) {
  const [busca] = useSearchParams();
  return (
    <PontoInicialDoVideo value={pontoPedido(busca)}>
      <EditorComPartes {...props} />
    </PontoInicialDoVideo>
  );
}
