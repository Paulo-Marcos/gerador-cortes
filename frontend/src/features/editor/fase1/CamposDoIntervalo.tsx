import { segParaHms } from '../timeUtils';
import { Icon } from '@/upgrade/Icon';
import { FERRAMENTA_ICONE } from '../salaDoEditor';

// Os dois tempos de um intervalo da live, cada um com "usar tempo atual". Saiu do
// BrutoContextStrip (a borda do corte) para servir também à passagem do tema (RN-60).

interface CamposDoIntervaloProps {
  inicio: string;
  fim: string;
  currentTime: number;
  onInicio: (hms: string) => void;
  onFim: (hms: string) => void;
}

export function CamposDoIntervalo({ inicio, fim, currentTime, onInicio, onFim }: CamposDoIntervaloProps) {
  const agora = segParaHms(Math.max(0, currentTime), true);
  return (
    <>
      <CampoDeTempo
        name="inicio_hms"
        rotulo="Início do intervalo"
        dica="Usar tempo atual no início"
        valor={inicio}
        agora={agora}
        onMudar={onInicio}
      />
      <span className="font-mono text-pequeno text-iris">→</span>
      <CampoDeTempo
        name="fim_hms"
        rotulo="Fim do intervalo"
        dica="Usar tempo atual no fim"
        valor={fim}
        agora={agora}
        onMudar={onFim}
      />
    </>
  );
}

interface CampoDeTempoProps {
  name: string;
  rotulo: string;
  dica: string;
  valor: string;
  agora: string;
  onMudar: (hms: string) => void;
}

function CampoDeTempo({ name, rotulo, dica, valor, agora, onMudar }: CampoDeTempoProps) {
  return (
    <div className="flex items-center gap-1">
      <input name={name} type="text"
        value={valor}
        onChange={(e) => onMudar(e.target.value)}
        spellCheck={false}
        autoComplete="off"
        className="h-7 w-[110px] rounded-campo border border-campo bg-poco px-2 font-mono text-pequeno tabular-nums text-fg focus-visible:border-iris focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-iris-suave"
        aria-label={rotulo}
      />
      <button
        type="button"
        aria-label={dica}
        title={dica}
        onClick={() => onMudar(agora)}
        className={FERRAMENTA_ICONE}
      >
        <Icon name="clock-3" />
      </button>
    </div>
  );
}
