/**
 * O cartão de um intervalo do painel de layout: bordas, modo e posicionamento
 * próprio. Tudo chega por props (sem estado do painel).
 */
import { useId, type ReactNode } from 'react';
import { CLASSES_DO_CAMPO } from '@/components/ui/field';
import { Tooltip } from '@/components/ui/tooltip';
import { limitar } from '@/lib/limitar';
import { cn } from '@/lib/utils';
import type { YoutubeLayoutMode, YoutubeLayoutRegion } from '@/shared/palco/youtubeLayout';
import type { LayoutPreset } from '@/types/presets';
import { Icon } from '@/upgrade/Icon';
import { FERRAMENTA_ICONE, FOCO } from '../../salaDoEditor';
import { segParaMmSs } from '../../timeUtils';
import { DefinirSplitButton } from '../DefinirSplitButton';
import { round, ROTULO_DA_SECAO } from './shared';
import { TimeField } from './TimeField';

// F-049: pares de botões ± de ajuste fino (passo FINE_STEP_SEG) ao redor
// dos campos Início/Fim. Cada clique ajusta a borda da região E faz seek
// no player para o novo tempo, permitindo ver o quadro exato.
const FINE_STEP_SEG = 0.1;

interface RegionItemProps {
  region: YoutubeLayoutRegion;
  active: boolean;
  duration: number;
  presetEmUsoNome: string | null;
  onSeek: () => void;
  onSeekTo: (seg: number) => void;
  onRemove: () => void;
  onChangeInicio: (seg: number) => void;
  onChangeFim: (seg: number) => void;
  onChangeModo: (modo: YoutubeLayoutMode) => void;
  /** F-060: limpa o override de posicionamento da regiao (volta a herdar). */
  onClearOverride: () => void;
  onAbrirPosicionamento: () => void;
  onAplicarPresetSegmento: (preset: LayoutPreset) => void;
}

export function RegionItem({
  region,
  active,
  duration,
  presetEmUsoNome,
  onSeek,
  onSeekTo,
  onRemove,
  onChangeInicio,
  onChangeFim,
  onChangeModo,
  onClearOverride,
  onAbrirPosicionamento,
  onAplicarPresetSegmento,
}: RegionItemProps) {
  const isShared = region.modo === 'compartilhada';
  // F-060: regioes full tambem tem override de posicionamento ({crop, slot}).
  const hasOverride = isShared
    ? region.compartilhada !== undefined && Object.keys(region.compartilhada).length > 0
    : region.full !== undefined && Object.keys(region.full).length > 0;

  // Replica o clamp de commitRegionInicio/Fim para que o seek caia no
  // mesmo ponto que será gravado. Sem isso, seek e valor salvo podem
  // divergir em até FINE_STEP_SEG nas bordas (inicio + 0.1, duration).
  const adjustInicio = (delta: number) => {
    const next = limitar(round(region.inicio + delta), 0, duration);
    if (next !== region.inicio) onChangeInicio(next);
    onSeekTo(next);
  };
  const adjustFim = (delta: number) => {
    const minFim = region.inicio + 0.1;
    const next = limitar(round(region.fim + delta), minFim, Math.max(minFim, duration));
    if (next !== region.fim) onChangeFim(next);
    onSeekTo(next);
  };

  return (
    <li
      className={cn(
        'rounded-campo border p-2',
        active ? 'border-iris-fio bg-iris-suave' : 'border-fio bg-vidro',
      )}
    >
      <CabecalhoDoIntervalo region={region} onSeek={onSeek} onRemove={onRemove} />
      {/* D-1230: o tempo precisa aparecer inteiro. As bordas ficam lado a lado enquanto
          cabem e, no painel estreito, o Fim desce de linha; o Modo não disputa largura. */}
      <div className="mt-2 flex flex-wrap gap-1.5">
        <BordaDoIntervalo
          rotulo="Início"
          campo="inicio"
          valorSeg={region.inicio}
          onAjustar={adjustInicio}
          onCommit={onChangeInicio}
        />
        <BordaDoIntervalo
          rotulo="Fim"
          campo="fim"
          valorSeg={region.fim}
          onAjustar={adjustFim}
          onCommit={onChangeFim}
        />
      </div>
      <label className="mt-1.5 flex flex-col gap-0.5 text-micro text-fg-3">
        Modo
        <select
          name="modo"
          value={region.modo}
          onChange={(e) => onChangeModo(e.target.value as YoutubeLayoutMode)}
          className={cn(CLASSES_DO_CAMPO, 'h-7 px-2 text-pequeno')}
        >
          <option value="full">Full</option>
          <option value="compartilhada">Compartilhada</option>
        </select>
      </label>
      <PosicionamentoDoIntervalo
        isShared={isShared}
        hasOverride={hasOverride}
        presetEmUsoNome={presetEmUsoNome}
        onClearOverride={onClearOverride}
        onAbrirPosicionamento={onAbrirPosicionamento}
        onAplicarPresetSegmento={onAplicarPresetSegmento}
      />
    </li>
  );
}

/** Modo e tempos do intervalo (clicar leva o player até ele), com o botão de remover. */
function CabecalhoDoIntervalo({
  region,
  onSeek,
  onRemove,
}: {
  region: YoutubeLayoutRegion;
  onSeek: () => void;
  onRemove: () => void;
}) {
  const tom = region.modo === 'compartilhada' ? 'text-info' : 'text-iris';

  return (
    <div className="flex items-center gap-2">
      <button
        type="button"
        onClick={onSeek}
        className={`flex flex-1 items-center gap-2 rounded-etiqueta text-left ${FOCO}`}
      >
        <span className={cn('inline-flex items-center gap-1.5 text-micro', tom)}>
          <span className="size-1.5 rounded-full bg-current" />
          {region.modo}
        </span>
        <span className="num text-micro tabular-nums text-fg-2">
          {segParaMmSs(region.inicio, true)} → {segParaMmSs(region.fim, true)}
        </span>
      </button>
      <Tooltip label="Remover intervalo" side="left">
        <button
          type="button"
          onClick={onRemove}
          aria-label="Remover intervalo"
          className={cn(FERRAMENTA_ICONE, 'hover:bg-erro/[.13] hover:text-erro')}
        >
          <Icon name="trash-2" />
        </button>
      </Tooltip>
    </div>
  );
}

/** Início ou Fim: o campo mm:ss entre os dois botões de ajuste fino. */
function BordaDoIntervalo({
  rotulo,
  campo,
  valorSeg,
  onAjustar,
  onCommit,
}: {
  rotulo: 'Início' | 'Fim';
  campo: 'inicio' | 'fim';
  valorSeg: number;
  onAjustar: (delta: number) => void;
  onCommit: (seg: number) => void;
}) {
  const borda = rotulo.toLowerCase();
  const idDoCampo = useId();

  // D-1230: o <label> não envolve os botões. Clicar num <label> aciona o primeiro
  // controle de dentro, e a linha do rótulo inteira recuava 0,1 s.
  return (
    <div className="flex flex-1 flex-col gap-0.5 text-micro text-fg-3">
      <label htmlFor={idDoCampo} className="self-start">
        {rotulo}
      </label>
      <div className="flex items-center gap-1">
        <FineStepButton
          label={`Recuar ${borda} 0,1s e ver o quadro`}
          onClick={() => onAjustar(-FINE_STEP_SEG)}
        >
          <Icon name="minus" />
        </FineStepButton>
        <div className="flex-1">
          <TimeField
            id={idDoCampo}
            campo={campo}
            valueSeg={valorSeg}
            ariaLabel={`${rotulo} do intervalo (mm:ss)`}
            onCommit={onCommit}
          />
        </div>
        <FineStepButton
          label={`Avançar ${borda} 0,1s e ver o quadro`}
          onClick={() => onAjustar(+FINE_STEP_SEG)}
        >
          <Icon name="plus" />
        </FineStepButton>
      </div>
    </div>
  );
}

function FineStepButton({
  label,
  onClick,
  children,
}: {
  label: string;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <Tooltip label={label} side="top">
      <button
        type="button"
        onClick={onClick}
        aria-label={label}
        className={`inline-flex h-7 w-5 flex-shrink-0 items-center justify-center rounded-etiqueta border border-fio-2 bg-vidro-2 text-fg-2 transition-colors duration-150 hover:bg-vidro-3 hover:text-fg motion-reduce:transition-none ${FOCO}`}
      >
        {children}
      </button>
    </Tooltip>
  );
}

/** De onde o intervalo tira o posicionamento, e como mudá-lo ou voltar a herdar. */
function PosicionamentoDoIntervalo({
  isShared,
  hasOverride,
  presetEmUsoNome,
  onClearOverride,
  onAbrirPosicionamento,
  onAplicarPresetSegmento,
}: {
  isShared: boolean;
  hasOverride: boolean;
  presetEmUsoNome: string | null;
  onClearOverride: () => void;
  onAbrirPosicionamento: () => void;
  onAplicarPresetSegmento: (preset: LayoutPreset) => void;
}) {
  return (
    <div className="mt-2 flex flex-col gap-1 rounded-ladrilho border border-fio bg-poco px-2 py-1.5">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className={ROTULO_DA_SECAO}>Posicionamento</span>
        {hasOverride && (
          <span className="rounded-pilula bg-iris-suave px-1.5 py-0.5 text-micro text-iris">
            personalizado
          </span>
        )}
        <div className="flex-1" />
        <DefinirSplitButton
          label="Mudar posicionamento"
          onOpenModal={onAbrirPosicionamento}
          onApplyPreset={onAplicarPresetSegmento}
          presetTipo={isShared ? 'posicionamento' : 'posicionamento_full'}
          compact
        />
        {hasOverride && (
          <Tooltip label="Voltar ao posicionamento do corte" side="left">
            <button
              type="button"
              onClick={onClearOverride}
              className={`inline-flex items-center gap-1 rounded-pilula bg-transparent px-1.5 text-micro text-fg-2 transition-colors duration-150 hover:text-fg motion-reduce:transition-none ${FOCO}`}
            >
              <Icon name="rotate-cw" />
              Reverter
            </button>
          </Tooltip>
        )}
      </div>
      <span className="truncate text-micro text-fg-3" title={presetEmUsoNome ?? undefined}>
        {presetEmUsoNome
          ? `Preset: ${presetEmUsoNome}`
          : hasOverride
            ? 'Personalizado neste segmento (não bate com preset salvo)'
            : 'Herda do corte'}
      </span>
    </div>
  );
}
