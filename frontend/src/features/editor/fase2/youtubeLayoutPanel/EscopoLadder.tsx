/**
 * A cascata de escopos do posicionamento no painel de layout (D-421). Tudo chega
 * por props (sem estado do painel).
 */
import { Tooltip } from '@/components/ui/tooltip';
import { cn } from '@/lib/utils';
import type { YoutubeLayoutMode } from '@/shared/palco/youtubeLayout';
import type { LayoutPreset, LayoutPresetTipo } from '@/types/presets';
import { Icon, type IconName } from '@/upgrade/Icon';
import { FERRAMENTA_ICONE, FOCO } from '../../salaDoEditor';
import { DefinirSplitButton } from '../DefinirSplitButton';
import type { LeituraDoPalco } from '../PalcoDoPosicionamento';
import { MODE_LABEL, MODE_SHORT, ROTULO_DA_SECAO, type TomDoEscopo } from './shared';

const ICONE_DO_TOM: Record<TomDoEscopo, string> = {
  iris: 'bg-iris-suave text-iris',
  info: 'bg-info/[.13] text-info',
};

// ─── EscopoLadder · D-421 ──────────────────────────────────────────────
// Substitui o DefinirPadroesCard (F-048), onde a cascata de escopos existia
// apenas como PROSA ("segmento > segmento (padrão) > corte > projeto >
// global") dentro de um card colapsado, a dois cliques de distância. Agora a
// cascata E a ordem visual das linhas — sempre aberta, do mais específico ao
// mais geral, com o escopo vencedor marcado.
//
// Duas remoções deliberadas:
//   - o toggle "Definindo Full|Compartilhada" era um FILTRO desenhado com o
//     mesmo segmented que define VALOR em outros dois pontos do painel; virou
//     um link discreto no cabeçalho da escada;
//   - o disclosure "Ajuste fino" (um único controle dentro) morreu.
//
// D-423: o "tipo do projeto" chegou a morar na linha Projeto desta escada e não
// coube — voltou para o cabeçalho, agora no ModoBlock. Esta escada trata de UMA
// coisa: de qual escopo sai o POSICIONAMENTO do modo selecionado.
//
// Referências: indicador "Modified in: <escopo>" do Settings do VS Code (expõe
// de onde o valor efetivo nasce, em vez de escondê-lo) e overrides de instância
// do Figma (herdado vs sobrescrito sempre visível, com caminho de volta).
interface EscopoLadderProps {
  /** F-060: qual modo a escada exibe e define (Full | Compartilhada). */
  modo: YoutubeLayoutMode;
  onAlternarModo: (modo: YoutubeLayoutMode) => void;
  /** Escopo que alimenta o corte agora — recebe o selo "em uso". */
  escopoAtivo: 'corte' | 'projeto' | 'global' | 'default';
  corteDefinido: boolean;
  projetoDefinido: boolean;
  globalDefinido: boolean;
  segmentoPadraoDefinido: boolean;
  presetCorteNome: string | null;
  presetProjetoNome: string | null;
  presetGlobalNome: string | null;
  presetSegmentoPadraoNome: string | null;
  onDefinirCorte: () => void;
  onDefinirProjeto: () => void;
  onDefinirGlobal: () => void;
  onDefinirSegmentoPadrao: () => void;
  onPresetCorte: (preset: LayoutPreset) => void;
  onPresetProjeto: (preset: LayoutPreset) => void;
  onPresetGlobal: (preset: LayoutPreset) => void;
  onPresetSegmentoPadrao: (preset: LayoutPreset) => void;
  onResetSegmentoPadrao: () => void;
  pendingProjeto: boolean;
  pendingGlobal: boolean;
  /** O palco de cada nível, que o preset completa. O segmento não tem palco próprio. */
  leiturasDoPalco?: Record<'corte' | 'projeto' | 'global', LeituraDoPalco>;
}

export function EscopoLadder({
  modo,
  onAlternarModo,
  escopoAtivo,
  corteDefinido,
  projetoDefinido,
  globalDefinido,
  segmentoPadraoDefinido,
  presetCorteNome,
  presetProjetoNome,
  presetGlobalNome,
  presetSegmentoPadraoNome,
  onDefinirCorte,
  onDefinirProjeto,
  onDefinirGlobal,
  onDefinirSegmentoPadrao,
  onPresetCorte,
  onPresetProjeto,
  onPresetGlobal,
  onPresetSegmentoPadrao,
  onResetSegmentoPadrao,
  pendingProjeto,
  pendingGlobal,
  leiturasDoPalco,
}: EscopoLadderProps) {
  const presetTipo: LayoutPresetTipo = modo === 'full' ? 'posicionamento_full' : 'posicionamento';

  return (
    <section>
      <CabecalhoDaEscada modo={modo} onAlternarModo={onAlternarModo} />

      {/* "Segmento (padrão)" e não "Segmento": o override por-região é outro
        escopo (LABEL_ESCOPO.segmento), editado no RegionItem. Dois rótulos
        iguais para escopos diferentes seriam desinformação. */}
      <DefinirScopeRow
        title="Segmento (padrão)"
        hint="base das regiões"
        icon="flag"
        tone="info"
        definido={segmentoPadraoDefinido}
        presetNome={presetSegmentoPadraoNome}
        presetTipo={presetTipo}
        onDefinir={onDefinirSegmentoPadrao}
        onPreset={onPresetSegmentoPadrao}
        onReset={segmentoPadraoDefinido ? onResetSegmentoPadrao : undefined}
        pendingDefinir={false}
      />
      <DefinirScopeRow
        title="Corte"
        icon="scissors"
        tone="iris"
        ativo={escopoAtivo === 'corte'}
        definido={corteDefinido}
        presetNome={presetCorteNome}
        presetTipo={presetTipo}
        onDefinir={onDefinirCorte}
        onPreset={onPresetCorte}
        palco={leiturasDoPalco?.corte}
        pendingDefinir={false}
      />
      <DefinirScopeRow
        title="Projeto"
        icon="folder"
        tone="info"
        ativo={escopoAtivo === 'projeto'}
        definido={projetoDefinido}
        presetNome={presetProjetoNome}
        presetTipo={presetTipo}
        onDefinir={onDefinirProjeto}
        onPreset={onPresetProjeto}
        palco={leiturasDoPalco?.projeto}
        pendingDefinir={pendingProjeto}
      />
      <DefinirScopeRow
        title="Global"
        icon="globe"
        tone="info"
        ativo={escopoAtivo === 'global'}
        definido={globalDefinido}
        presetNome={presetGlobalNome}
        presetTipo={presetTipo}
        onDefinir={onDefinirGlobal}
        onPreset={onPresetGlobal}
        palco={leiturasDoPalco?.global}
        pendingDefinir={pendingGlobal}
      />
      {escopoAtivo === 'default' && (
        <p className="mt-1 text-micro text-fg-3">
          nenhum escopo definido — usando o fallback da aplicação
        </p>
      )}
    </section>
  );
}

/** Título da escada, o atalho para ver o outro modo e a regra da ordem. */
function CabecalhoDaEscada({
  modo,
  onAlternarModo,
}: {
  modo: YoutubeLayoutMode;
  onAlternarModo: (modo: YoutubeLayoutMode) => void;
}) {
  const outroModo: YoutubeLayoutMode = modo === 'full' ? 'compartilhada' : 'full';

  return (
    <>
      <div className="flex items-center gap-2">
        <span className={ROTULO_DA_SECAO}>Posicionamento</span>
        <div className="flex-1" />
        <Tooltip label={`Ver e definir os padrões de ${MODE_LABEL[outroModo]}`} side="left">
          <button
            type="button"
            onClick={() => onAlternarModo(outroModo)}
            className={`inline-flex items-center gap-1 rounded-etiqueta px-1.5 py-0.5 text-micro text-iris transition-colors duration-150 hover:bg-iris-suave motion-reduce:transition-none ${FOCO}`}
          >
            {MODE_SHORT[modo]}
            <Icon name="arrow-left-right" />
          </button>
        </Tooltip>
      </div>
      <p className="mb-1.5 mt-0.5 text-micro text-fg-3">
        do mais específico ao mais geral — o primeiro definido vence
      </p>
    </>
  );
}

// Um degrau da escada. D-1246: grade de duas linhas. Na 1ª, o título e os botões,
// cada um na sua coluna (o título quebra linha em vez de passar por baixo do
// Definir); na 2ª, a nota e o estado do escopo com a largura toda, inteiros: no
// painel de 274 px a coluna do texto tinha ~100 px e eles saíam cortados.
function DefinirScopeRow({
  title,
  hint,
  icon,
  definido,
  presetNome,
  presetTipo,
  tone,
  ativo = false,
  onDefinir,
  onPreset,
  palco,
  onReset,
  pendingDefinir,
}: {
  title: string;
  /** Nota curta ao lado do titulo (ex.: onde este escopo se aplica). */
  hint?: string;
  icon: IconName;
  /** Tem JSON salvo neste escopo (i.e. nao cai para o proximo da escada). */
  definido: boolean;
  /** Nome do preset salvo que bate com o config atual deste escopo. */
  presetNome: string | null;
  /** F-060: tipo de preset listado no dropdown (por modo). */
  presetTipo: LayoutPresetTipo;
  tone: TomDoEscopo;
  /** D-421: escopo que efetivamente alimenta o corte agora. */
  ativo?: boolean;
  onDefinir: () => void;
  onPreset: (preset: LayoutPreset) => void;
  palco?: LeituraDoPalco;
  /** Opcional: limpa este escopo (usado pelo Segmento p/ voltar a herdar). */
  onReset?: () => void;
  pendingDefinir: boolean;
}) {
  let subtitulo: string;
  if (!definido) subtitulo = 'Não definido — cai para o próximo';
  else if (presetNome) subtitulo = `Preset: ${presetNome}`;
  else subtitulo = 'Personalizado (não bate com preset salvo)';

  return (
    <div
      className={cn(
        'mb-1 grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-2 gap-y-0.5 rounded-ladrilho border p-1.5 last:mb-0',
        ativo ? 'border-iris-fio bg-iris-suave' : 'border-fio bg-vidro',
      )}
    >
      <span
        className={cn(
          'inline-flex size-6 flex-shrink-0 items-center justify-center rounded-full',
          ICONE_DO_TOM[tone],
        )}
      >
        <Icon name={icon} />
      </span>
      <div className="flex min-w-0 flex-wrap items-baseline gap-x-1.5">
        <span className="text-pequeno font-semibold text-fg">{title}</span>
        {ativo && (
          <span
            className="flex-none rounded-pilula bg-iris-suave px-1.5 text-micro text-iris"
            title="É deste escopo que o corte está lendo agora"
          >
            em uso
          </span>
        )}
      </div>
      <div className="flex flex-none items-center gap-2">
        <DefinirSplitButton
          label="Definir"
          onOpenModal={onDefinir}
          onApplyPreset={onPreset}
          palco={palco}
          presetTipo={presetTipo}
          pending={pendingDefinir}
        />
        {onReset && (
          <Tooltip label="Remover este padrão (volta a herdar)" side="left">
            <button
              type="button"
              onClick={onReset}
              aria-label="Remover padrão"
              className={cn(FERRAMENTA_ICONE, 'hover:bg-erro/[.13] hover:text-erro')}
            >
              <Icon name="trash-2" />
            </button>
          </Tooltip>
        )}
      </div>
      <div className="col-span-2 col-start-2 text-micro text-fg-3">
        {hint && <div>{hint}</div>}
        <div>{subtitulo}</div>
      </div>
    </div>
  );
}
