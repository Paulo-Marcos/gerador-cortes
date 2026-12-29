import { Icon } from '@/upgrade/Icon';
import { FERRAMENTA_TEXTO } from '../salaDoEditor';
import { segParaHms } from '../timeUtils';
import {
  PARTES_MAXIMAS,
  dizerAtrasoDaWebcam,
  partesDaWebcam,
  webcamSemResposta,
  type ParteDaSincronia,
  type SincroniaMedida,
} from './regrasDaParte';

interface Props {
  medida?: SincroniaMedida;
  partes: ParteDaSincronia[];
  ajusteInteiroMs: number;
  /** `abrir`: a parte nasce já no ajuste. */
  onAcrescentar: (novas: ParteDaSincronia[], abrir: boolean) => void;
}

/**
 * RN-56: a webcam atrasou a live inteira. O bruto não corrige, porque o tamanho exato não se
 * sabe; aqui se diz quanto parece, e o operador ajusta ou deixa. As duas respostas viram
 * partes do corte (RN-64): ficam gravadas, e remover a parte traz o aviso de volta.
 */
export function AvisoDaWebcam({ medida, partes, ajusteInteiroMs, onAcrescentar }: Props) {
  const atrasadas = webcamSemResposta(medida, partes, ajusteInteiroMs);
  if (!atrasadas.length) return null;
  const cabem = partes.length + atrasadas.length <= PARTES_MAXIMAS;
  const responder = (corrigir: boolean) => onAcrescentar(partesDaWebcam(atrasadas, corrigir), corrigir);
  return (
    <div role="note" className="flex flex-col gap-1.5 rounded-campo border border-fio px-2.5 py-2 text-pequeno">
      <h4 className="m-0 flex items-center gap-1.5 text-pequeno font-semibold text-fg">
        <Icon name="triangle-alert" className="flex-none text-aviso" />
        A webcam parece fora da voz na live inteira
      </h4>
      <ul aria-label="Onde a webcam parece fora da voz" className="m-0 flex list-none flex-col gap-0.5 p-0">
        {atrasadas.map((a) => (
          <li key={a.inicio_seg} className="text-fg-2">
            <span className="whitespace-nowrap font-mono tabular-nums text-fg">
              {segParaHms(a.inicio_seg)} → {segParaHms(a.fim_seg)}
            </span>{' '}
            {dizerAtrasoDaWebcam(a.atraso_ms)}
          </li>
        ))}
      </ul>
      <p className="m-0 leading-[1.4] text-fg-2">
        O bruto não corrige sozinho: sem um trecho certo para comparar, o valor é aproximado. Ajuste e confira de ouvido.
      </p>
      <div className="flex flex-wrap gap-1.5">
        <button
          type="button"
          className={FERRAMENTA_TEXTO}
          disabled={!cabem}
          title={cabem ? undefined : `Um corte aceita até ${PARTES_MAXIMAS} partes.`}
          onClick={() => responder(true)}
        >
          Ajustar a webcam
        </button>
        <button
          type="button"
          className={FERRAMENTA_TEXTO}
          disabled={!cabem}
          title={cabem ? undefined : `Um corte aceita até ${PARTES_MAXIMAS} partes.`}
          onClick={() => responder(false)}
        >
          Deixar como está
        </button>
      </div>
    </div>
  );
}
