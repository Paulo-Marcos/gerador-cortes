import { segParaHms } from '../timeUtils';
import { FERRAMENTA_TEXTO } from '../salaDoEditor';
import { formatarComSinal } from './descreverOBruto';
import {
  NOME_DO_ALVO,
  PARTES_MAXIMAS,
  partesDoGesto,
  situacaoDaAutomatica,
  type GestoDaAutomatica,
  type ParteAutomatica,
  type ParteDaSincronia,
  type SincroniaMedida,
} from './regrasDaParte';

// RN-64: o que a medida da live (RN-56) achou fora dentro deste corte, e o que o bruto
// faz com isso. Antes ela agia calada: não dava para saber, nem para discordar.

interface Props {
  medida?: SincroniaMedida;
  falhou: boolean;
  partes: ParteDaSincronia[];
  ajusteInteiroMs: number;
  /** `abrir`: a parte nasce já no ajuste ("Mudar"). */
  onAcrescentar: (novas: ParteDaSincronia[], abrir: boolean) => void;
}

const SEM_LISTA = {
  sem_medida: 'Esta live ainda não foi medida: a medida roda antes do próximo bruto.',
  sem_sinal: 'A medida automática não conseguiu comparar boca e voz nesta live.',
  medida: 'A medida automática não achou parte fora neste corte.',
};

export function PartesAutomaticas({ medida, falhou, partes, ajusteInteiroMs, onAcrescentar }: Props) {
  if (!medida) {
    return falhou ? <Aviso>Não foi possível ler o que a medida automática achou.</Aviso> : null;
  }
  // Com a live inteira atrasada, "não achou parte fora" seria mentira: quem fala é o aviso dela.
  if (medida.webcam_atrasada?.length && !medida.automaticas.length) return null;
  if (!medida.automaticas.length) return <Aviso>{SEM_LISTA[medida.medida]}</Aviso>;
  return (
    <div className="flex flex-col gap-1.5">
      <h4 className="m-0 text-pequeno font-semibold text-fg">Achadas pela medida automática</h4>
      <ul aria-label="Partes achadas pela medida automática" className="m-0 flex list-none flex-col gap-1.5 p-0">
        {medida.automaticas.map((automatica) => (
          <ItemDaMedida
            key={`${automatica.camada}-${automatica.inicio_seg}`}
            automatica={automatica}
            partes={partes}
            ajusteInteiroMs={ajusteInteiroMs}
            onAcrescentar={onAcrescentar}
          />
        ))}
      </ul>
    </div>
  );
}

function Aviso({ children }: { children: string }) {
  return <p className="m-0 text-pequeno text-fg-3">{children}</p>;
}

const ROTULO: Record<GestoDaAutomatica, string> = {
  aceitar: 'Aceitar',
  mudar: 'Mudar',
  desligar: 'Desligar',
  desligar_o_resto: 'Desligar o resto',
};

interface ItemProps extends Pick<Props, 'partes' | 'ajusteInteiroMs' | 'onAcrescentar'> {
  automatica: ParteAutomatica;
}

function ItemDaMedida({ automatica, partes, ajusteInteiroMs, onAcrescentar }: ItemProps) {
  const { texto, gestos } = situacaoDaAutomatica(automatica, partes, ajusteInteiroMs);
  const inicio = segParaHms(automatica.inicio_seg);
  return (
    <li className="flex flex-col gap-1.5 rounded-campo border border-fio px-2.5 py-2">
      <span className="text-pequeno text-fg">
        <span className="whitespace-nowrap font-mono tabular-nums">
          {inicio} → {segParaHms(automatica.fim_seg)}
        </span>{' '}
        <span className="text-fg-2">
          {NOME_DO_ALVO[automatica.camada]} {formatarComSinal(automatica.atraso_ms)} ms
        </span>
      </span>
      <span className="text-pequeno text-fg-2">{texto}</span>
      {gestos.length ? (
        <div className="flex flex-wrap gap-1.5">
          {gestos.map((gesto) => {
            const novas = partesDoGesto(gesto, automatica, partes);
            const cabem = partes.length + novas.length <= PARTES_MAXIMAS;
            return (
              <button
                key={gesto}
                type="button"
                className={FERRAMENTA_TEXTO}
                disabled={!cabem}
                title={cabem ? undefined : `Um corte aceita até ${PARTES_MAXIMAS} partes.`}
                aria-label={`${ROTULO[gesto]}: parte automática de ${inicio}`}
                onClick={() => onAcrescentar(novas, gesto === 'mudar')}
              >
                {ROTULO[gesto]}
              </button>
            );
          })}
        </div>
      ) : null}
    </li>
  );
}
