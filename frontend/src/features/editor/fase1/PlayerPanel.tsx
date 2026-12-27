import { forwardRef, useEffect, useImperativeHandle, useLayoutEffect, useRef, useState, type CSSProperties } from 'react';
import { useFuncaoEstavel } from '@/hooks/useFuncaoEstavel';
import { useVideoPlayer, type PlayerHandle } from '@/hooks/useVideoPlayer';
import { useVelocidadeNoVideo } from '@/hooks/useVelocidadeNoVideo';
import { useLipSyncPreview, type EstadoLipSync } from '@/hooks/useLipSyncPreview';
import { avisoDoTrechoEm } from './avisoDoTrecho';
import { findDesvioAtTime } from './desvioUtils';
import { ImagemDaParte, type PreviaDaParte } from './ImagemDaParte';
import { OuvirEmenda } from './OuvirEmenda';
import type { Desvio } from '@/types/models';
import { Icon } from '@/upgrade/Icon';
import { PalcoSobreOQuadro } from './PalcoSobreOQuadro';
import { usePontoInicial } from './pontoInicial';

/** O selo de canto do palco ("BRUTO · pronto", "sem cortes"): pílula escura sobre o quadro. */
const SELO_DO_PALCO =
  'pointer-events-none absolute top-2 inline-flex h-6 items-center gap-1.5 rounded-pilula bg-veu px-2.5 font-mono text-micro text-fg';

export type { PlayerHandle };

// ─── D-409: retomar de onde parou ────────────────────────────────────────
// Sair do corte e voltar (passar por Configuracoes, por exemplo) recomecava
// o video no inicio, porque `loadedmetadata` sempre reposicionava em
// inicioSeg. A posicao fica no localStorage por corte: e conveniencia de
// navegacao, nao dado do dominio — nao vale um round-trip nem uma coluna.
const POSICAO_PREFIXO = 'bruto:posicao:';
/** Margem para considerar que o corte foi assistido ate o fim. */
const MARGEM_FIM_SEG = 1;

function lerPosicaoSalva(chave: string | undefined): number | null {
  if (!chave) return null;
  try {
    const bruto = localStorage.getItem(POSICAO_PREFIXO + chave);
    if (bruto === null) return null;
    const seg = Number(bruto);
    return Number.isFinite(seg) ? seg : null;
  } catch {
    // Modo privado / storage bloqueado: sem retomada, e so isso.
    return null;
  }
}

function gravarPosicaoSalva(chave: string | undefined, seg: number) {
  if (!chave) return;
  try {
    localStorage.setItem(POSICAO_PREFIXO + chave, String(seg));
  } catch {
    // idem: perder a retomada nunca pode quebrar a reproducao.
  }
}

/**
 * Onde o video deve comecar. Cai em `inicioSeg` quando nao ha posicao salva,
 * quando ela ficou FORA do corte (o corte foi reenquadrado no In/Out desde a
 * ultima visita) ou quando o corte ja tinha sido visto ate o fim — nesses
 * casos retomar levaria a um ponto que nao pertence mais ao corte, ou ao
 * ultimo segundo dele.
 */
export function posicaoInicialDoVideo(
  salva: number | null,
  inicioSeg: number,
  fimSeg: number,
): number {
  if (salva === null || salva < inicioSeg) return inicioSeg;
  if (fimSeg > 0 && salva >= fimSeg - MARGEM_FIM_SEG) return inicioSeg;
  return salva;
}

/**
 * `HAVE_METADATA`: o navegador já conhece a duração e aceita ir a um instante.
 *
 * O `loadedmetadata` pode ter passado antes de o player escutar, então ele também olha se os
 * metadados já chegaram. Isso vale uma vez por corte aberto (`corteAbertoRef`): o efeito roda
 * de novo a cada edição, e refazer a ida moveria o vídeo no meio do trabalho. Trocar o vídeo
 * zera o `readyState` na hora, e quem leva ao corte é o `loadedmetadata` da carga nova.
 */
const TEM_METADADOS = 1;

// ─────────────────────────────────────────────────────────────
// PlayerPanel — replica `design_reference/src/v2_bruto.jsx:627-649`.
// Panel header "Player" + badge "video original · 4K" + display
// "<rate>× · <timecode>" a direita. Conteudo: <video> 16:9 centralizado.
//
// O antigo painel inferior (prev/next aprovados) saiu para o
// BrutoContextStrip — substituido pelo bloco IN/OUT/DUR.
//
// D-599: o palco do upgrade de layout — o vídeo vira um retângulo preto
// centralizado, com proporção fixa, cantos de 5 px e um selo em mono no
// canto. Sem moldura de painel em volta: no design o palco É o painel, e a
// imagem manda no enquadramento. As variantes do legado e do Workbench
// saíram com as cascas (D-728).
// ─────────────────────────────────────────────────────────────

interface Props {
  src: string;
  inicioSeg: number;
  fimSeg: number;
  desvios?: Desvio[];
  /** Velocidade atual do player (1.25 etc). Exibida no header. */
  playbackRate?: number;
  smartPlay?: boolean;
  onTimeUpdate?: (currentTime: number) => void;
  // F-063: sincronia fina de áudio (lip-sync).
  /** Proxy de áudio do corte; habilita o preview ao vivo do offset. */
  audioPreviewSrc?: string;
  /** Tempo de vídeo (s) correspondente ao início do proxy de áudio. */
  audioPreviewStartSec?: number;
  /** Offset atual (ms), aplicado ao áudio do preview. */
  audioOffsetMs?: number;
  /** D-1095: o fone da pergunta do som (aba Decisões) liga o preview aqui. */
  ouvirSincronia?: boolean;
  /** Em que pé o preview está, para a pergunta do som mostrar. */
  onEstadoDaSincronia?: (estado: EstadoLipSync) => void;
  /** RN-64: a imagem das partes com sincronia própria, vista com o fone ligado. */
  partesDaPrevia?: PreviaDaParte;
  /** Proporção do palco ('16/9' no bruto, '9/16' no short). */
  proporcao?: string;
  /** Selo do canto superior esquerdo: "BRUTO · 1080p", "FINAL · grade". */
  selo?: string;
  /** D-409: identidade do corte para lembrar onde a reprodução parou. Sem
   *  ela o player continua sempre começando no início do corte. */
  posicaoKey?: string;
}

export const PlayerPanel = forwardRef<PlayerHandle, Props>(function PlayerPanel(
  {
    src,
    inicioSeg,
    fimSeg,
    desvios,
    playbackRate = 1,
    smartPlay,
    onTimeUpdate,
    audioPreviewSrc,
    audioPreviewStartSec = 0,
    audioOffsetMs = 0,
    ouvirSincronia = false,
    onEstadoDaSincronia,
    partesDaPrevia,
    proporcao = '16/9',
    selo,
    posicaoKey,
  },
  ref,
) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const audioRef = useRef<HTMLAudioElement>(null);
  const controls = useVideoPlayer(videoRef);
  useImperativeHandle(ref, () => controls, [controls]);
  const lastTimeRef = useRef(0);
  const corteAbertoRef = useRef<string | null>(null);
  const pontoInicial = usePontoInicial();

  // D-228: mantém a última `onTimeUpdate` num ref para não recriar o listener de
  // `timeupdate` quando o pai passa um callback novo a cada render — antes, isso
  // desanexava/reanexava o listener a cada troca de corte.
  const onTimeUpdateRef = useRef(onTimeUpdate);
  onTimeUpdateRef.current = onTimeUpdate;

  // D-1095: a Sincronia do áudio virou a pergunta 3 da aba Decisões. Aqui fica
  // só o preview, porque ele precisa deste <video>.
  const podePreview = !!audioPreviewSrc;
  const estadoPreview = useLipSyncPreview(videoRef, audioRef, {
    enabled: ouvirSincronia && podePreview,
    proxyStartSec: audioPreviewStartSec,
    offsetMs: audioOffsetMs,
  });
  const avisarEstado = useFuncaoEstavel((estado: EstadoLipSync) => onEstadoDaSincronia?.(estado));
  useEffect(() => avisarEstado(estadoPreview), [avisarEstado, estadoPreview]);

  // D-409: ultimo segundo ja persistido, para nao escrever no localStorage a
  // cada `timeupdate` (o evento dispara ~4x/s).
  const posicaoGravadaRef = useRef(-1);
  // D-511: o segundo corrente EM ESTADO, e não só no ref.
  //
  // O ref existe para não re-renderizar a cada `timeupdate` (~4x/s); a legenda
  // precisa do contrário — ela SÓ existe se a tela redesenhar. Guardar os dois
  // é o preço de mostrar algo que muda com o tempo sem redesenhar o resto.
  const [segundoNaTela, setSegundoNaTela] = useState(inicioSeg);

  useLayoutEffect(() => { // antes do fundo do palco, que copia o quadro num efeito comum
    const video = videoRef.current;
    if (!video) return;
    const onTime = () => {
      const t = video.currentTime;
      const prev = lastTimeRef.current;
      lastTimeRef.current = t;
      setSegundoNaTela(t);
      onTimeUpdateRef.current?.(t);

      if (Math.abs(t - posicaoGravadaRef.current) >= 1) {
        posicaoGravadaRef.current = t;
        gravarPosicaoSalva(posicaoKey, t);
      }

      if (fimSeg > 0 && !video.paused && prev < fimSeg && t >= fimSeg && t - prev < 1) {
        video.pause();
        return;
      }

      if (smartPlay && desvios?.length && !video.paused) {
        // D-1238: pula até onde o render volta, o fim do bloco que sai.
        const salto = findDesvioAtTime(desvios, video.currentTime);
        if (salto) video.currentTime = salto.endSec;
      }
    };
    const onLoaded = () => {
      const alvo = pontoInicial ?? posicaoInicialDoVideo(lerPosicaoSalva(posicaoKey), inicioSeg, fimSeg);
      video.currentTime = alvo;
      lastTimeRef.current = alvo;
      corteAbertoRef.current = posicaoKey ?? '';
      posicaoGravadaRef.current = alvo;
    };
    if (video.readyState >= TEM_METADADOS && corteAbertoRef.current !== (posicaoKey ?? '')) onLoaded();
    video.addEventListener('timeupdate', onTime);
    video.addEventListener('loadedmetadata', onLoaded);
    return () => {
      video.removeEventListener('timeupdate', onTime);
      video.removeEventListener('loadedmetadata', onLoaded);
    };
  }, [src, inicioSeg, fimSeg, desvios, smartPlay, posicaoKey, pontoInicial]);

  // D-450: a prop `playbackRate` era so rotulo — quem aplicava era o
  // `playerRef` do EditorPage, ainda nulo quando a preferencia chega, e o
  // chip anunciava 1,50x com o video rodando em 1,00x. Agora o estado do
  // D-511: recalculada a cada `timeupdate`. Barato: uma varredura sobre uma
  // lista de trechos que raramente passa de uma dezena.
  const aviso = avisoDoTrechoEm(desvios ?? [], segundoNaTela);

  // React e a fonte unica: o <video> segue a prop.
  useVelocidadeNoVideo(videoRef, playbackRate, src);

  // ── D-599: o palco · D-1157: sobre o próprio quadro parado e desfocado ──
  // O design tira a moldura e centraliza um retângulo de proporção
  // fixa. `container-type: inline-size` faz o palco medir em `cqw`.
  // D-1150 (§7.3): o motivo do trecho que sai vem numa legenda (vidro chapado,
  // `bg-pop`, sem `backdrop-filter`: o vídeo está tocando, §3.6) com o "Sai · …",
  // a frase e o "Ouvir a emenda". A proporção entra por variável (§9.3).
  const geometria = { '--proporcao': proporcao } as CSSProperties;
  return (
    <section className="flex h-full min-h-0 flex-col gap-2">
      <PalcoSobreOQuadro videoRef={videoRef} chave={src}>
        <div
          style={geometria}
          className="relative h-full max-w-full overflow-hidden rounded-cartao bg-palco shadow-painel-luz [aspect-ratio:var(--proporcao)] [container-type:inline-size]"
        >
          <video
            ref={videoRef}
            src={src}
            controls
            preload="metadata"
            crossOrigin="anonymous"
            className="block h-full w-full"
          />
          <ImagemDaParte videoRef={videoRef} src={src} ligada={estadoPreview === 'pronto'} previa={partesDaPrevia} />

          {selo ? <span className={`${SELO_DO_PALCO} left-2`}>{selo}</span> : null}

          {smartPlay ? (
            <span className={`${SELO_DO_PALCO} right-2`}>
              <Icon name="scissors" />
              sem cortes
            </span>
          ) : null}

          {/* D-511/D-1091: o que sai, por quê e onde emenda. Ver o que se perde no
              instante em que se perde é o que permite discordar do corte. */}
          {aviso ? (
            <div className="pointer-events-none absolute inset-x-[10%] bottom-[14%] flex justify-center">
              <div className="flex max-w-[560px] flex-col gap-1.5 rounded-bloco border border-fio-2 bg-pop px-4 py-3 text-fg shadow-pop-luz">
                <span className="font-mono text-pequeno text-erro">{aviso.titulo}</span>
                <p className="text-corpo text-fg">{aviso.justificativa}</p>
                <OuvirEmenda aviso={aviso} videoRef={videoRef} />
              </div>
            </div>
          ) : null}
        </div>
      </PalcoSobreOQuadro>

      {podePreview ? (
        <audio
          ref={audioRef}
          src={audioPreviewSrc}
          preload="auto"
          crossOrigin="anonymous"
          className="hidden"
        />
      ) : null}
    </section>
  );
});
