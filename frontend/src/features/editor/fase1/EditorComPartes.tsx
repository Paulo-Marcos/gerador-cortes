import { EditorFase1, type PropsDoEditorFase1 } from './EditorFase1';
import type { ParteDaSincronia } from './regrasDaParte';
import { usePartesDaSincronia } from './usePartesDaSincronia';

interface Props extends Omit<PropsDoEditorFase1, 'porParte'> {
  onPartesDaSincroniaChange: (partes: ParteDaSincronia[]) => void;
}

/** A bancada com a sincronia por parte (RN-64): lê a medida da live e a entrega à pergunta
 *  do som e ao player, que ficam em lados opostos da tela. */
export function EditorComPartes({ onPartesDaSincroniaChange, ...props }: Props) {
  const porParte = usePartesDaSincronia({
    corte: props.corte,
    statusDoBruto: props.brutoStatus?.status,
    ajusteInteiroMs: props.audioOffsetMs ?? 0,
    currentTime: props.currentTime,
    onMudar: onPartesDaSincroniaChange,
    onTocarDe: (seg) => {
      props.onSeek(seg);
      props.playerRef.current?.play();
    },
  });
  return <EditorFase1 {...props} porParte={porParte} />;
}
