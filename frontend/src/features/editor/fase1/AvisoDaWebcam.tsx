import { Icon } from '@/upgrade/Icon';
import { FERRAMENTA_TEXTO } from '../salaDoEditor';
import { segParaHms } from '../timeUtils';
import {
  PARTES_MAXIMAS,
  cercaDe,
  dizerAtrasoDaWebcam,
  ladoDaVoz,
  partesDaWebcam,
  respostaDoApp,
  webcamSemResposta,
  type ParteDaSincronia,
  type RespostaDoApp,
  type SincroniaMedida,
  type WebcamAtrasada,
} from './regrasDaParte';

interface Props {
  medida?: SincroniaMedida;
  partes: ParteDaSincronia[];
  ajusteInteiroMs: number;
  /** O corte já tem bruto: a correção vem ao refazê-lo, e não ao aprovar. */
  temBruto?: boolean;
  /** `abrir`: a parte nasce já no ajuste. */
  onAcrescentar: (novas: ParteDaSincronia[], abrir: boolean) => void;
}

const POR_QUE_NAO = 'sem um trecho certo para comparar, o valor é aproximado. Ajuste e confira de ouvido.';

/** O título, e o que acontece se ninguém responder. */
function dizer(resposta: RespostaDoApp, ms: number, temBruto: boolean): [string, string] {
  if (resposta === 'ja_corrigiu') {
    return [`O bruto já saiu com a webcam corrigida em ${cercaDe(ms)}`, 'Se ainda parecer fora, ajuste e refaça o bruto.'];
  }
  if (resposta === 'corrige') {
    return [`A webcam parece ${cercaDe(ms)} ${ladoDaVoz(ms)}`, `Ao ${temBruto ? 'refazer o bruto' : 'aprovar'}, o app corrige.`];
  }
  if (resposta === 'pouco') {
    return ['A webcam parece um pouco fora da voz', `Parece só ${cercaDe(ms)} fora, e parte pode ser erro da medida. O app não corrige sozinho.`];
  }
  return ['A webcam parece fora da voz na live inteira', `O bruto não corrige sozinho: ${POR_QUE_NAO}`];
}

/**
 * RN-56: a webcam atrasou a live inteira. Aqui se diz quanto parece e o que o app faz sozinho.
 * Responder é opcional: ajustar antes ou deixar como está viram partes do corte (RN-64), ficam
 * gravadas e vencem o app; remover a parte traz o aviso de volta.
 */
export function AvisoDaWebcam({ medida, partes, ajusteInteiroMs, temBruto = false, onAcrescentar }: Props) {
  const atrasadas = webcamSemResposta(medida, partes, ajusteInteiroMs);
  if (!atrasadas.length) return null;
  const resposta = respostaDoApp(medida, atrasadas);
  const [titulo, texto] = dizer(resposta, atrasadas[0].atraso_ms, temBruto);
  const cabem = partes.length + atrasadas.length <= PARTES_MAXIMAS;
  const semEspaco = cabem ? undefined : `Um corte aceita até ${PARTES_MAXIMAS} partes.`;
  const responder = (corrigir: boolean) => onAcrescentar(partesDaWebcam(atrasadas, corrigir), corrigir);
  return (
    <div role="note" className="flex flex-col gap-1.5 rounded-campo border border-fio px-2.5 py-2 text-pequeno">
      <h4 className="m-0 flex items-center gap-1.5 text-pequeno font-semibold text-fg">
        <Icon
          name={resposta === 'ja_corrigiu' ? 'circle-check' : 'triangle-alert'}
          className={`flex-none ${resposta === 'ja_corrigiu' ? 'text-ok' : 'text-aviso'}`}
        />
        {titulo}
      </h4>
      {resposta === 'nao_corrige' ? <OndeParece atrasadas={atrasadas} /> : null}
      <p className="m-0 leading-[1.4] text-fg-2">{texto}</p>
      <div className="flex flex-wrap gap-1.5">
        <button type="button" className={FERRAMENTA_TEXTO} disabled={!cabem} title={semEspaco} onClick={() => responder(true)}>
          {resposta === 'corrige' ? 'Ajustar antes' : 'Ajustar a webcam'}
        </button>
        <button type="button" className={FERRAMENTA_TEXTO} disabled={!cabem} title={semEspaco} onClick={() => responder(false)}>
          Deixar como {resposta === 'ja_corrigiu' ? 'veio da live' : 'está'}
        </button>
      </div>
    </div>
  );
}

function OndeParece({ atrasadas }: { atrasadas: WebcamAtrasada[] }) {
  return (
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
  );
}
