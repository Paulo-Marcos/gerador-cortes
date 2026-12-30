import { useState } from 'react';
import { Segmented } from '@/components/ui/segmented';
import { segParaHms } from '../timeUtils';
import { FERRAMENTA_ICONE, FERRAMENTA_TEXTO, FOCO } from '../salaDoEditor';
import { Icon } from '@/upgrade/Icon';
import { CamposDoIntervalo } from './CamposDoIntervalo';
import { formatarComSinal } from './descreverOBruto';
import { PartesAutomaticas } from './PartesAutomaticas';
import {
  ATRASO_MAXIMO_MS,
  NOME_DO_ALVO,
  PARTES_MAXIMAS,
  criarParteNoCursor,
  descreverAtraso,
  emOrdem,
  guardarParte,
  lerRascunho,
  problemaDaParte,
  rascunhoDe,
  rascunhoDiz,
  type AlvoDaParte,
  type ParteDaSincronia,
  type Rascunho,
} from './regrasDaParte';
import { AvisoDaWebcam } from './AvisoDaWebcam';
import type { PartesDoSom } from './usePartesDaSincronia';

// RN-64: "o mesmo corte tem uma parte certa e outra fora". Abaixo do ajuste do corte
// inteiro, o operador marca a parte e ajusta só ela. Cada passo já vale na prévia e vai
// no Salvar, com desfazer, como o resto do corte.

/** Quanto antes da parte o "Ver" começa: dá para comparar o certo com o ajustado. */
const ANTES_DA_PARTE_SEG = 2;
const PASSOS = [-1000, -100, -10, 10, 100, 1000];
const ALVOS = (Object.keys(NOME_DO_ALVO) as AlvoDaParte[]).map((valor) => ({ valor, rotulo: NOME_DO_ALVO[valor] }));

interface Props extends PartesDoSom {
  ajusteInteiroMs: number;
  /** Liga a prévia; ausente enquanto não há áudio do corte para ouvir. */
  onVer?: () => void;
}

export function PartesDaSincronia(props: Props) {
  const { corte, lista, mudar, medida, falhou, currentTime, tocarDe, ajusteInteiroMs, onVer } = props;
  const [emEdicao, setEmEdicao] = useState<number | null>(null);
  const noCursor = criarParteNoCursor(corte, lista, currentTime, ajusteInteiroMs);
  const cheio = lista.length >= PARTES_MAXIMAS;

  function guardar(parte: ParteDaSincronia, indice?: number) {
    const guardada = guardarParte(lista, parte, indice);
    mudar(guardada.partes);
    return guardada.indice;
  }
  function acrescentar(novas: ParteDaSincronia[], abrir: boolean) {
    const partes = emOrdem([...lista, ...novas]);
    mudar(partes);
    setEmEdicao(abrir ? partes.indexOf(novas[0]) : null);
  }
  function ver(parte: ParteDaSincronia) {
    onVer?.();
    tocarDe(Math.max(corte.inicio_seg, parte.inicio_seg - ANTES_DA_PARTE_SEG));
  }

  return (
    <div className="mt-1 flex flex-col gap-2 border-t border-fio pt-2.5">
      <AvisoDaWebcam
        medida={medida}
        partes={lista}
        ajusteInteiroMs={ajusteInteiroMs}
        temBruto={Boolean(corte.arquivo_clip_path)}
        onAcrescentar={acrescentar}
      />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="m-0 text-pequeno font-semibold text-fg">Só uma parte está fora?</h4>
        <button
          type="button"
          className={FERRAMENTA_TEXTO}
          disabled={cheio || !noCursor}
          title={cheio ? `Um corte aceita até ${PARTES_MAXIMAS} partes.` : noCursor ? undefined : 'Não cabe uma parte aqui: leve o vídeo para fora das que já existem.'}
          onClick={() => noCursor && setEmEdicao(guardar(noCursor))}
        >
          <Icon name="plus" />
          Marcar parte aqui
        </button>
      </div>
      <p className="m-0 text-pequeno leading-[1.4] text-fg-2">
        <strong className="font-semibold text-fg">Muda:</strong> só a imagem, só nesse pedaço.{' '}
        <strong className="font-semibold text-fg">Fica:</strong> a voz, a legenda e o resto do corte.
      </p>

      {lista.length ? (
        <ul aria-label="Partes ajustadas à mão" className="m-0 flex list-none flex-col gap-1.5 p-0">
          {lista.map((parte, i) => (
            <li key={i} className="flex flex-col gap-2 rounded-campo border border-fio px-2.5 py-2">
              <CabecalhoDaParte
                parte={parte}
                aberta={emEdicao === i}
                foraDoCorte={parte.fim_seg <= corte.inicio_seg || parte.inicio_seg >= corte.fim_seg}
                onVer={() => ver(parte)}
                onMudar={() => setEmEdicao(emEdicao === i ? null : i)}
                onRemover={() => {
                  setEmEdicao(null);
                  mudar(lista.filter((_, j) => j !== i));
                }}
              />
              {emEdicao === i ? (
                <AjusteDaParte
                  parte={parte}
                  outras={lista.filter((_, j) => j !== i)}
                  currentTime={currentTime}
                  ajusteInteiroMs={ajusteInteiroMs}
                  onGuardar={(nova) => setEmEdicao(guardar(nova, i))}
                />
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}

      <PartesAutomaticas
        medida={medida}
        falhou={falhou}
        partes={lista}
        ajusteInteiroMs={ajusteInteiroMs}
        onAcrescentar={acrescentar}
      />
    </div>
  );
}

interface CabecalhoDaParteProps {
  parte: ParteDaSincronia;
  aberta: boolean;
  foraDoCorte: boolean;
  onVer: () => void;
  onMudar: () => void;
  onRemover: () => void;
}

function CabecalhoDaParte({ parte, aberta, foraDoCorte, onVer, onMudar, onRemover }: CabecalhoDaParteProps) {
  const inicio = segParaHms(parte.inicio_seg);
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span className="min-w-0 flex-1 text-pequeno text-fg">
        <span className="whitespace-nowrap font-mono tabular-nums">
          {inicio} → {segParaHms(parte.fim_seg)}
        </span>{' '}
        <span className="text-fg-2">
          {parte.atraso_ms ? `${NOME_DO_ALVO[parte.alvo]} ${formatarComSinal(parte.atraso_ms)}\u00a0ms` : 'como está na live'}
          {foraDoCorte ? ' (fora do corte)' : ''}
        </span>
      </span>
      <button type="button" className={FERRAMENTA_ICONE} title="Tocar 2 s antes, com o ajuste" aria-label={`Tocar a parte de ${inicio} com o ajuste`} onClick={onVer}>
        <Icon name="play" />
      </button>
      <button type="button" className={FERRAMENTA_ICONE} title="Mudar" aria-label={`Mudar a parte de ${inicio}`} aria-expanded={aberta} onClick={onMudar}>
        <Icon name={aberta ? 'chevron-up' : 'edit-3'} />
      </button>
      <button type="button" className={FERRAMENTA_ICONE} title="Remover" aria-label={`Remover a parte de ${inicio}`} onClick={onRemover}>
        <Icon name="trash-2" />
      </button>
    </div>
  );
}

interface AjusteDaParteProps {
  parte: ParteDaSincronia;
  outras: ParteDaSincronia[];
  currentTime: number;
  ajusteInteiroMs: number;
  onGuardar: (parte: ParteDaSincronia) => void;
}

function AjusteDaParte({ parte, outras, currentTime, ajusteInteiroMs, onGuardar }: AjusteDaParteProps) {
  const [rascunho, setRascunho] = useState(() => rascunhoDe(parte));
  const [problema, setProblema] = useState<string | null>(null);
  // Desfazer (Ctrl+Z) muda a parte por fora: aí o campo segue a parte.
  const [vista, setVista] = useState(parte);
  if (vista !== parte) {
    setVista(parte);
    if (!rascunhoDiz(rascunho, parte)) {
      setRascunho(rascunhoDe(parte));
      setProblema(null);
    }
  }

  function tentar(mudanca: Partial<Rascunho>, alvo: AlvoDaParte = parte.alvo) {
    const novo = { ...rascunho, ...mudanca };
    setRascunho(novo);
    const lida = lerRascunho(novo, alvo);
    const motivo = typeof lida === 'string' ? lida : problemaDaParte(lida, outras);
    setProblema(motivo);
    if (!motivo && typeof lida !== 'string') onGuardar(lida);
  }
  const andar = (passo: number) => {
    const ms = Math.max(-ATRASO_MAXIMO_MS, Math.min(ATRASO_MAXIMO_MS, parte.atraso_ms + passo));
    tentar({ ms: String(ms) });
  };

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-1.5">
        <CamposDoIntervalo
          inicio={rascunho.inicio}
          fim={rascunho.fim}
          currentTime={currentTime}
          onInicio={(inicio) => tentar({ inicio })}
          onFim={(fim) => tentar({ fim })}
        />
      </div>
      <Segmented
        cheio
        aria-label="O que está fora nesta parte"
        value={parte.alvo}
        opcoes={ALVOS}
        onValueChange={(alvo) => tentar({}, alvo)}
      />
      <p className="m-0 text-pequeno text-fg-3">
        Quase sempre é a webcam. Use imagem toda quando a webcam e a tela atrasam juntas.
      </p>
      <div className="grid grid-cols-6 gap-1">
        {PASSOS.map((passo) => (
          <button
            key={passo}
            type="button"
            aria-label={`${passo > 0 ? 'Somar' : 'Tirar'} ${Math.abs(passo)} ms nesta parte`}
            onClick={() => andar(passo)}
            className={`h-8 min-w-0 rounded-pilula border border-fio-2 bg-transparent font-mono text-pequeno tabular-nums text-fg transition-colors duration-150 hover:bg-vidro-2 motion-reduce:transition-none ${FOCO}`}
          >
            {passo > 0 ? `+${passo}` : `−${-passo}`}
          </button>
        ))}
      </div>
      <div className="flex items-center gap-1.5">
        <input
          name="atraso_ms"
          type="text"
          inputMode="numeric"
          aria-label="Ajuste desta parte, em ms"
          value={rascunho.ms}
          onChange={(e) => tentar({ ms: e.target.value })}
          className="h-8 w-[76px] rounded-campo border border-campo bg-poco px-2 text-right font-mono text-pequeno tabular-nums text-fg focus-visible:border-iris focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-iris-suave"
        />
        <span className="text-pequeno text-fg-2">ms</span>
      </div>
      {problema ? (
        <p role="alert" className="m-0 text-pequeno text-erro">
          {problema} Ainda vale o ajuste anterior.
        </p>
      ) : (
        <p className="m-0 text-pequeno text-fg-2">
          {descreverAtraso(parte.atraso_ms)}
          {ajusteInteiroMs ? ' Este é o ajuste total da parte: o do corte inteiro não soma.' : ''}
        </p>
      )}
    </div>
  );
}
