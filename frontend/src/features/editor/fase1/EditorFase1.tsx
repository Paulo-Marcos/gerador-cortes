import { useCallback, useState, type RefObject } from 'react';
import { Panel, PanelGroup, PanelResizeHandle } from 'react-resizable-panels';
import type { Corte, StatusBrutoResponse } from '@/types/models';
import { PlayerPanel, type PlayerHandle } from './PlayerPanel';
import { TimelinePanel } from './TimelinePanel';
import { PainelComFaixaDoBruto } from './FaixaDoBruto';
import { seloDoPlayer } from '../useBruto';
import { RightTabsPanel } from './RightTabsPanel';
import { useSomDoCorte, type SincroniaPorParte } from './useSomDoCorte';
import type { TrechosRiscados } from '../useTrechosRiscados';
import { Icon } from '@/upgrade/Icon';
import { FERRAMENTA_ICONE } from '../salaDoEditor';
import { trechosNoFoco } from '@/upgrade/modoFoco';
import { useModoFocoAtivo } from '@/upgrade/useModoFoco';

// ─────────────────────────────────────────────────────────────
// EditorFase1 — layout do Bruto (`01_BRUTO.md > Layout geral`)
// adaptado por decisao Paulo: containers redimensionaveis via
// react-resizable-panels (em vez de grid CSS fixo).
//
// Esquerda (62% default):
//   - Player (65% default, min 30%)
//   - Timeline (35% default, min 15% ou o que ela mostra: pisoDaLinhaDoTempo)
// Direita (38%): RightTabsPanel span vertical inteiro.
//
// Container do Player CRESCE para ocupar espaco quando a Timeline e
// reduzida (resize). O waveform interno usa height:'auto' do WaveSurfer
// para preencher o painel sem deixar faixa cinza embaixo.
// ─────────────────────────────────────────────────────────────

// D-599: a casca nova tem outra geometria (o palco manda no enquadramento e a
// coluna direita e mais estreita). Chave de persistencia propria para que o
// layout que o Paulo ajustou numa casca nao seja imposto a outra.
const PANEL_PERSIST_AP = 'editor-fase1-panels-ap';
const TRECHOS_RECOLHIDOS_KEY = 'editor-trechos-recolhidos';

/** D-610: a coluna de trechos pode sair do caminho; a escolha é lembrada. */
function useTrechosRecolhidos(): [boolean, () => void, boolean] {
  // D-1085: no foco a coluna (partesDoEditor.colunaDeTrechos) some SEM mexer na escolha lembrada abaixo.
  const foco = useModoFocoAtivo();
  const [recolhidos, setRecolhidos] = useState(() => {
    try {
      return window.localStorage.getItem(TRECHOS_RECOLHIDOS_KEY) === '1';
    } catch {
      return false;
    }
  });
  const alternar = useCallback(() => {
    setRecolhidos((atual) => {
      try {
        window.localStorage.setItem(TRECHOS_RECOLHIDOS_KEY, atual ? '0' : '1');
      } catch {
        // sem localStorage vale só nesta visita
      }
      return !atual;
    });
  }, []);
  const { recolhidos: efetivo, mostrarReabrir } = trechosNoFoco(recolhidos, foco);
  return [efetivo, alternar, mostrarReabrir];
}

export interface PropsDoEditorFase1 {
  videoSrc: string;
  audioSrc: string;
  waveformPeaksSrc: string;
  corte: Corte;
  audioOffsetSec: number;
  currentTime: number;
  playbackRate: number;
  brutoStatus?: StatusBrutoResponse;
  brutoPronto?: boolean;
  playerRef: RefObject<PlayerHandle | null>;
  // F-063: sincronia fina de áudio (lip-sync).
  audioPreviewSrc?: string;
  audioPreviewStartSec?: number;
  audioOffsetMs?: number;
  onAudioOffsetChange: (ms: number) => void;
  /** RN-64: vem do EditorComPartes, que lê a medida. */
  porParte?: SincroniaPorParte;
  onTimeUpdate: (t: number) => void;
  onSeek: (seg: number) => void;
  onChangeSpeed: (delta: number) => void;
  onSetInicioAqui: () => void;
  onSetFimAqui: () => void;
  onAtualizarAudioTimeline: () => void;
  trechoLocked: boolean;
  onToggleTrechoLocked: () => void;
  pointerMode: boolean;
  onTogglePointerMode: () => void;
  smartPlay: boolean;
  onToggleSmartPlay: () => void;
  selectedDesvioIdx: number | null;
  onSelectDesvioByTime: (time: number) => void;
  onAdicionarTrechoAqui: () => void;
  onGerarBruto: () => void;
  onAtualizarTranscricao: () => void;
  onChangeDesvio: (idx: number, novoInicio: string, novoFim: string) => void;
  riscados: TrechosRiscados;
  onCriarCorteDaSelecao: (inicioHms: string, fimHms: string, titulo: string) => void;
  onDividirCorteAqui: () => void;
  dividindoCorte: boolean;
  onJuntarProximoCorte?: () => void;
  juntandoCorte?: boolean;
  /** D-412: inicio (s) e numero do proximo corte, para a marca na onda. */
  proximoInicioSeg?: number;
  proximoNumero?: number;
  onAlternarVelocidade?: () => void;
  onGerarManual: () => void;
  onGerarTrechosIA: (provider: 'claude' | 'gemini') => void;
  pending: {
    bruto?: boolean;
    transcricao?: boolean;
    adicionando?: boolean;
    removendo?: boolean;
    claude?: { isPending: boolean; provider?: string };
  };
}

export function EditorFase1({
  videoSrc,
  audioSrc,
  waveformPeaksSrc,
  corte,
  audioOffsetSec,
  currentTime,
  playbackRate,
  brutoStatus,
  brutoPronto: brutoProntoProp,
  playerRef,
  audioPreviewSrc,
  audioPreviewStartSec,
  audioOffsetMs,
  onAudioOffsetChange, porParte,
  onTimeUpdate,
  onSeek,
  onChangeSpeed,
  onSetInicioAqui,
  onSetFimAqui,
  onAtualizarAudioTimeline,
  trechoLocked,
  onToggleTrechoLocked,
  pointerMode,
  onTogglePointerMode,
  smartPlay,
  onToggleSmartPlay,
  selectedDesvioIdx,
  onSelectDesvioByTime,
  onAdicionarTrechoAqui,
  onGerarBruto,
  onAtualizarTranscricao,
  onChangeDesvio,
  riscados,
  onCriarCorteDaSelecao,
  onDividirCorteAqui,
  dividindoCorte,
  onJuntarProximoCorte,
  juntandoCorte,
  proximoInicioSeg,
  proximoNumero,
  onAlternarVelocidade,
  onGerarManual,
  onGerarTrechosIA,
  pending,
}: PropsDoEditorFase1) {
  const brutoPronto = brutoProntoProp ?? !!brutoStatus?.clip_gerado;
  const statusBruto =
    (brutoStatus?.status as 'idle' | 'processando' | 'concluido' | 'erro') ?? 'idle';
  const [trechosRecolhidos, alternarTrechos, mostrarReabrir] = useTrechosRecolhidos();
  const { som, noPlayer } = useSomDoCorte({ corteId: corte.id, audioPreviewSrc, audioPreviewStartSec, audioOffsetMs, onAudioOffsetChange, ...porParte });

  return (
    <div className="flex h-full min-w-0">
      <PanelGroup
        direction="horizontal"
        autoSaveId={`${PANEL_PERSIST_AP}-h`}
        className="h-full min-w-0 flex-1 gap-3.5 pb-1"
      >
        {/* Esquerda: Player (cresce) + Timeline (compact rente aos timecodes) */}
        {/* No design a coluna direita e uma faixa fixa de 320px; aqui ela
          continua redimensionavel (decisao anterior do Paulo) com o default
          aproximado dessa largura. */}
        <Panel id="bancada-centro" defaultSize={68} minSize={40} order={1}>
          <PanelGroup
            direction="vertical"
            /* Sem autoSaveId: quem guarda o arrasto é a linha do tempo (tamanhoDaLinhaDoTempo). */
          >
            <Panel minSize={30} order={1}>
              <PlayerPanel
                ref={playerRef}
                selo={seloDoPlayer(brutoPronto, brutoStatus?.status)}
                src={videoSrc}
                inicioSeg={corte.inicio_seg}
                fimSeg={corte.fim_seg}
                desvios={corte.desvios ?? []}
                playbackRate={playbackRate}
                smartPlay={smartPlay}
                onTimeUpdate={onTimeUpdate}
                {...noPlayer}
              />
            </Panel>
            <PanelResizeHandle className="h-2 transition-colors hover:bg-fio" />
            <PainelComFaixaDoBruto defaultSize={35} minSize={15} order={2} corte={corte} audioOffsetMs={audioOffsetMs ?? 0}>
              <TimelinePanel
                audioSrc={audioSrc}
                waveformPeaksSrc={waveformPeaksSrc}
                audioOffsetSec={audioOffsetSec}
                inicioSeg={corte.inicio_seg}
                fimSeg={corte.fim_seg}
                desvios={corte.desvios ?? []}
                alertas={corte.alertas_conferir}
                corteId={corte.id}
                currentTime={currentTime}
                playbackRate={playbackRate}
                playerRef={playerRef}
                onSeek={onSeek}
                onChangeSpeed={onChangeSpeed}
                onSetInicioAqui={onSetInicioAqui}
                onSetFimAqui={onSetFimAqui}
                onAtualizarAudioTimeline={onAtualizarAudioTimeline}
                locked={trechoLocked}
                onToggleLocked={onToggleTrechoLocked}
                pointer={pointerMode}
                onTogglePointer={onTogglePointerMode}
                smartPlay={smartPlay}
                onToggleSmartPlay={onToggleSmartPlay}
                onSelectDesvio={onSelectDesvioByTime}
                onAdicionarTrechoAqui={onAdicionarTrechoAqui}
                onChangeDesvio={onChangeDesvio}
                onCriarCorteDaSelecao={onCriarCorteDaSelecao}
                onDividirAqui={onDividirCorteAqui}
                dividindo={dividindoCorte}
                onJuntarProximo={onJuntarProximoCorte}
                juntando={juntandoCorte}
                proximoInicioSeg={proximoInicioSeg}
                proximoNumero={proximoNumero}
                onAlternarVelocidade={onAlternarVelocidade}
                onGerarBruto={onGerarBruto}
                brutoPronto={brutoPronto}
                brutoStatus={statusBruto}
              />
            </PainelComFaixaDoBruto>
          </PanelGroup>
        </Panel>

        {trechosRecolhidos ? null : (
          <PanelResizeHandle className="w-2 transition-colors hover:bg-fio" />
        )}

        {/* Direita: RightTabsPanel vertical inteiro */}
        {/* 32% e não 26%: com 462px da casca, 26% de 1366px dava ~230px e a lista
          quebrava palavra por letra; 32% fica perto dos 320px do design. */}
        {trechosRecolhidos ? null : (
          <Panel
            id="bancada-trechos"
            defaultSize={32}
            minSize={26}
            order={2}
          >
            <RightTabsPanel
              onRecolher={alternarTrechos}
              corteId={corte.id}
              janela={corte}
              desvios={corte.desvios ?? []}
              selectedDesvioIdx={selectedDesvioIdx}
              onSeek={onSeek}
              onAdicionarTrechoAqui={onAdicionarTrechoAqui}
              riscados={riscados}
              onGerarManual={onGerarManual}
              onGerarTrechosIA={onGerarTrechosIA}
              pendingTrechos={pending}
              transcricao={corte.transcricao_corte}
              currentTime={currentTime}
              onAtualizarTranscricao={onAtualizarTranscricao}
              transcricaoAtualizando={!!pending.transcricao}
              som={som}
            />
          </Panel>
        )}
      </PanelGroup>
      {mostrarReabrir ? (
        <div className="flex flex-none flex-col items-center py-2 pl-2">
          <button
            type="button"
            className={FERRAMENTA_ICONE}
            onClick={alternarTrechos}
            title={`Mostrar trechos, ordem e transcrição (${(corte.desvios ?? []).length} trechos)`}
            aria-label="Mostrar a coluna de trechos"
          >
            <Icon name="panel-right-open" />
          </button>
        </div>
      ) : null}
    </div>
  );
}
