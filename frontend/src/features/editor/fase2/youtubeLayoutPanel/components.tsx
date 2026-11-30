/**
 * O bloco de MODO do YoutubeLayoutPanel (E-006): as pílulas Full | Comp. e as
 * duas decisões de modo. Tudo chega por props (sem estado do painel). A escada
 * de posicionamento e o cartão de intervalo têm arquivo próprio (D-1210).
 */
import { Tooltip } from '@/components/ui/tooltip';
import { cn } from '@/lib/utils';
import type { YoutubeLayoutMode } from '@/shared/palco/youtubeLayout';
import { Icon, type IconName } from '@/upgrade/Icon';
import { FERRAMENTA_ICONE, FOCO } from '../../salaDoEditor';
import type { OrigemDoTipo } from '../youtubeLayoutPadrao';
import {
  legendaDoModoDoCorte,
  MODE_LABEL,
  MODE_SHORT,
  ROTULO_DA_SECAO,
  type TomDoEscopo,
} from './shared';

const TEXTO_DO_TOM: Record<TomDoEscopo, string> = { iris: 'text-iris', info: 'text-info' };

// ─── ModePills — segmented Full | Comp. reutilizavel ───────────────────
// D-421: extraido do InlineModeToggle para que a linha Projeto da EscopoLadder
// use as mesmas pilulas sem arrastar junto o rotulo e o layout de linha.
//
// D-423: `flex-none`. Sem ele as pilulas eram o item flexivel da linha e, num
// painel estreito, encolhiam ate a segunda (COMP.) sair pela direita — que o
// container do painel corta com `overflow-x-hidden`. Resultado: so dava para
// clicar FULL. Agora quem cede espaco e o rotulo (truncate), nunca o controle.
export function ModePills({
  value,
  onChange,
  pending,
  herdando = false,
}: {
  value: YoutubeLayoutMode;
  onChange: (modo: YoutubeLayoutMode) => void;
  pending?: boolean;
  /** Nenhuma pílula fica pressed: o valor efetivo vem de outro escopo. */
  herdando?: boolean;
}) {
  return (
    <div className="inline-flex flex-none items-center gap-0.5 rounded-pilula border border-fio bg-poco p-0.5">
      {(['full', 'compartilhada'] as const).map((m) => {
        const pressed = !herdando && value === m;
        return (
          <button
            key={m}
            type="button"
            onClick={() => onChange(m)}
            disabled={pending}
            aria-pressed={pressed}
            title={MODE_LABEL[m]}
            className={cn(
              `h-6 rounded-pilula px-2.5 text-micro transition-colors duration-150 disabled:cursor-wait disabled:opacity-60 motion-reduce:transition-none ${FOCO}`,
              pressed ? 'bg-iris-suave text-iris-2' : 'bg-transparent text-fg-2 hover:text-fg',
            )}
          >
            {/* Rótulo curto (COMP.) como nos chips de região; o nome completo
                fica no title. */}
            {MODE_SHORT[m]}
          </button>
        );
      })}
    </div>
  );
}

// ─── ModoBlock — as DUAS decisões de modo, lado a lado ─────────────────
// D-423: o "modo com que novos cortes nascem" morava dentro da linha Projeto da
// escada de posicionamento (D-421), espremido entre o ícone e o botão "Definir
// ▾" — e a pílula COMP. simplesmente não cabia, ficando fora da área visível.
// Não dava para escolher Compartilhada como padrão do projeto.
//
// Duas mudanças de fundo, além de destravar o clique:
//   - MODO deixou de ser um detalhe de um dos degraus da escada. Modo (o quê se
//     compõe) e posicionamento (onde cada coisa entra) são decisões diferentes;
//     agora são dois blocos, e a escada volta a ser só cascata de
//     posicionamento — que é o que o título dela diz.
//   - as duas linhas de modo ficam adjacentes e com o MESMO widget, então
//     "este corte está em Full porque o projeto está em Full" se lê numa
//     olhada, e mudar o padrão é um clique na linha de baixo.
export function ModoBlock({
  modoCorte,
  onChangeModoCorte,
  herdando,
  onResetCorte,
  tipoProjeto,
  origemTipoProjeto,
  onChangeTipoProjeto,
  pendingProjeto,
}: {
  modoCorte: YoutubeLayoutMode;
  onChangeModoCorte: (modo: YoutubeLayoutMode) => void;
  /** I-025: quando true, nenhuma pílula fica pressed — o corte herda do projeto. */
  herdando: boolean;
  /** D-421: devolve o corte ao modo do projeto. Ausente quando já coincidem. */
  onResetCorte?: () => void;
  tipoProjeto: YoutubeLayoutMode;
  /** D-970: de onde vem o `tipoProjeto` — a legenda do corte que herda cita a fonte real. */
  origemTipoProjeto: OrigemDoTipo;
  onChangeTipoProjeto: (modo: YoutubeLayoutMode) => void;
  pendingProjeto: boolean;
}) {
  return (
    <section className="mt-2 rounded-ladrilho border border-fio bg-vidro px-2 py-1">
      <span className={ROTULO_DA_SECAO}>Modo</span>
      <ModoRow
        icon="scissors"
        tone="iris"
        label="Este corte"
        caption={legendaDoModoDoCorte(herdando, origemTipoProjeto, tipoProjeto)}
        value={modoCorte}
        onChange={onChangeModoCorte}
        herdando={herdando}
        onReset={onResetCorte}
        resetLabel="Voltar ao modo do projeto"
      />
      <ModoRow
        icon="folder"
        tone="info"
        label="Novos cortes"
        caption="padrão do projeto"
        value={tipoProjeto}
        onChange={onChangeTipoProjeto}
        pending={pendingProjeto}
      />
    </section>
  );
}

// Uma linha do ModoBlock. O rótulo é quem encolhe; as pílulas são `flex-none` e
// ficam sempre alcançáveis por mais estreito que o painel esteja — a regressão que
// o D-423 corrige. D-1246: a legenda não divide a largura com as pílulas (no painel
// de 274 px sobravam ~90 px e ela saía cortada): desce para a 2ª linha da grade,
// da coluna do rótulo até o fim, e quebra linha em vez de cortar.
function ModoRow({
  icon,
  tone,
  label,
  caption,
  value,
  onChange,
  herdando = false,
  pending,
  onReset,
  resetLabel,
}: {
  icon: IconName;
  tone: TomDoEscopo;
  label: string;
  caption: string;
  value: YoutubeLayoutMode;
  onChange: (modo: YoutubeLayoutMode) => void;
  herdando?: boolean;
  pending?: boolean;
  onReset?: () => void;
  resetLabel?: string;
}) {
  return (
    <div className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-1.5 py-1">
      <Icon name={icon} className={cn('flex-none', TEXTO_DO_TOM[tone])} />
      <div className="truncate text-micro font-semibold text-fg">{label}</div>
      <div className="flex flex-none items-center gap-1.5">
        {onReset && resetLabel && (
          <Tooltip label={resetLabel} side="left">
            <button
              type="button"
              onClick={onReset}
              aria-label={resetLabel}
              className={FERRAMENTA_ICONE}
            >
              <Icon name="rotate-cw" />
            </button>
          </Tooltip>
        )}
        <ModePills value={value} onChange={onChange} herdando={herdando} pending={pending} />
      </div>
      <div className="col-span-2 col-start-2 text-micro text-fg-3">{caption}</div>
    </div>
  );
}
