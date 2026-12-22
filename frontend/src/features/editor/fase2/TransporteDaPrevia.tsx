import { useEffect, useState, type RefObject } from 'react';
import type { PlayerRef } from '@remotion/player';
import { effectiveShortcutSpecs, shortcutCombo, type ShortcutId } from '@/shared/atalhos/shortcutsRegistry';
import { Icon, type IconName } from '@/upgrade/Icon';
import { useModoFocoAtivo } from '@/upgrade/useModoFoco';
import { BotaoModoFoco } from '../BotaoModoFoco';
import { FERRAMENTA_ICONE, FERRAMENTA_TEXTO, FOCO } from '../salaDoEditor';
import { segParaMmSs } from '../timeUtils';
import type { NavegacaoPorCena } from './navegarPorCena';
import { useTempoDoPlayer, type RelogioDoPlayer } from './relogioDoPlayer';

// Issue 563: os controles do player da Pós. A barra nativa do Remotion saiu na D-1273
// porque cobria um terço do quadro; o transporte volta FORA do vídeo, como no
// Editor. Buscar no tempo é com a linha do tempo, logo abaixo e sempre à vista.

interface Props {
  playerRef: RefObject<PlayerRef | null>;
  /** O Player remonta quando ela muda: os ouvintes têm de ser refeitos. */
  playerKey: string;
  relogio: RelogioDoPlayer;
  duracaoSeg: number;
  velocidade: { taxa: number; alternar: () => void };
  navegacao?: NavegacaoPorCena;
}

/** O rótulo com a tecla em uso (a reatribuída pelo operador, se houver). */
function comTecla(rotulo: string, id: ShortcutId): string {
  const spec = effectiveShortcutSpecs().find((s) => s.id === id);
  if (!spec) return rotulo;
  const tecla = shortcutCombo(spec).replace('ARROWLEFT', '←').replace('ARROWRIGHT', '→');
  return `${rotulo} (${tecla})`;
}

/** Tocando, volume e mudo como o Player os tem agora. */
function useEstadoDoPlayer(playerRef: Props['playerRef'], playerKey: string) {
  const [tocando, setTocando] = useState(false);
  const [volume, setVolume] = useState(1);
  const [mudo, setMudo] = useState(false);

  useEffect(() => {
    const p = playerRef.current;
    if (!p) return;
    const ler = () => {
      setTocando(p.isPlaying());
      setVolume(p.getVolume());
    };
    const aoMudarMudo = () => setMudo(p.isMuted());
    ler();
    p.addEventListener('play', ler);
    p.addEventListener('pause', ler);
    p.addEventListener('ended', ler);
    p.addEventListener('volumechange', ler);
    p.addEventListener('mutechange', aoMudarMudo);
    return () => {
      p.removeEventListener('play', ler);
      p.removeEventListener('pause', ler);
      p.removeEventListener('ended', ler);
      p.removeEventListener('volumechange', ler);
      p.removeEventListener('mutechange', aoMudarMudo);
    };
  }, [playerRef, playerKey]);

  // O Player novo nasce com som: devolve o mudo que o operador tinha escolhido.
  useEffect(() => {
    if (mudo) playerRef.current?.mute();
  }, [playerRef, playerKey, mudo]);

  return { tocando, volume, mudo };
}

export function TransporteDaPrevia({ playerRef, playerKey, relogio, duracaoSeg, velocidade, navegacao }: Props) {
  const { tocando, volume, mudo } = useEstadoDoPlayer(playerRef, playerKey);
  const foco = useModoFocoAtivo();
  const semCenas = !navegacao?.temCenas;
  const taxa = velocidade.taxa.toLocaleString('pt-BR', { maximumFractionDigits: 2 });
  return (
    <div
      role="group"
      aria-label="Controles do player"
      data-testid="transporte-da-previa"
      className="flex flex-none items-center gap-1 px-3 py-1.5"
    >
      <BotaoDoTransporte
        icone="chevrons-left"
        rotulo={comTecla('Cena anterior', 'pos.cenaAnterior')}
        onClick={() => navegacao?.irPara('anterior')}
        disabled={semCenas}
      />
      <BotaoDoTransporte
        icone={tocando ? 'pause' : 'play'}
        rotulo={comTecla(tocando ? 'Pausar' : 'Tocar', 'player.togglePlay')}
        onClick={() => playerRef.current?.toggle()}
      />
      <BotaoDoTransporte
        icone="chevrons-right"
        rotulo={comTecla('Próxima cena', 'pos.proximaCena')}
        onClick={() => navegacao?.irPara('proxima')}
        disabled={semCenas}
      />
      <TempoDoTransporte relogio={relogio} duracaoSeg={duracaoSeg} />
      <span className="flex-1" />
      <BotaoDoTransporte
        icone={mudo || volume === 0 ? 'volume-x' : 'volume-2'}
        rotulo={mudo ? 'Ligar o som' : 'Tirar o som'}
        onClick={() => (mudo ? playerRef.current?.unmute() : playerRef.current?.mute())}
      />
      <input
        type="range"
        name="volume_da_previa"
        aria-label="Volume"
        min={0}
        max={1}
        step={0.05}
        value={mudo ? 0 : volume}
        onChange={(e) => {
          playerRef.current?.unmute();
          playerRef.current?.setVolume(Number(e.target.value));
        }}
        // Com o foco num campo, os atalhos sem Ctrl se calam: soltar o mouse os devolve.
        onPointerUp={(e) => e.currentTarget.blur()}
        className={`h-1 w-16 cursor-pointer accent-foco ${FOCO}`}
      />
      <button
        type="button"
        title={comTecla('Alternar 1x e a velocidade de trabalho', 'pos.alternarVelocidade')}
        aria-label={`Velocidade ${taxa}x: alternar 1x e a velocidade de trabalho`}
        onClick={velocidade.alternar}
        className={`${FERRAMENTA_TEXTO} num`}
      >
        {taxa}x
      </button>
      <BotaoDoTransporte
        icone="maximize"
        rotulo="Só o vídeo em tela cheia"
        onClick={() => playerRef.current?.requestFullscreen()}
      />
      <BotaoModoFoco ativo={foco} tela="pos" />
    </div>
  );
}

function BotaoDoTransporte({
  icone,
  rotulo,
  onClick,
  disabled,
}: {
  icone: IconName;
  rotulo: string;
  onClick: () => void;
  disabled?: boolean;
}) {
  return (
    <button type="button" title={rotulo} aria-label={rotulo} onClick={onClick} disabled={disabled} className={FERRAMENTA_ICONE}>
      <Icon name={icone} />
    </button>
  );
}

/** Só este trecho assina o relógio: os botões não re-renderizam a cada quadro (D-657). */
function TempoDoTransporte({ relogio, duracaoSeg }: { relogio: RelogioDoPlayer; duracaoSeg: number }) {
  const segundo = useTempoDoPlayer(relogio, Math.floor);
  return (
    <span className="num text-pequeno ml-1 whitespace-nowrap text-fg-2">
      {segParaMmSs(segundo)} / {segParaMmSs(duracaoSeg)}
    </span>
  );
}
