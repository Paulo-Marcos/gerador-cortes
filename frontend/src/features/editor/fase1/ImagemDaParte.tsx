import { useEffect, useRef, type RefObject } from 'react';
import { momentoDaParte, passoDoSegundoVideo, recorteDoAlvo } from './passoDaImagem';
import type { PedacoDaPrevia, SincroniaMedida } from './regrasDaParte';

export interface PreviaDaParte {
  pedacos: PedacoDaPrevia[];
  caixas?: SincroniaMedida['caixas'];
}

interface Fonte {
  videoRef: RefObject<HTMLVideoElement | null>;
  src: string;
  /** Para quem também desenha este vídeo em outro lugar (o palco do short, RN-88). */
  segundoRef?: RefObject<HTMLVideoElement | null>;
}

interface Props extends Fonte {
  /** O fone tocando: sem ele o player mostra a live como ela é. */
  ligada: boolean;
  previa?: PreviaDaParte;
}

/**
 * RN-64: a prévia de uma parte. Um segundo vídeo mudo, com a mesma fonte, toca em
 * `t + atraso` por cima do player, recortado no que a parte ajusta: é o que o bruto vai
 * colar ali. O player principal continua dono do tempo, dos controles e da voz.
 */
export function ImagemDaParte({ videoRef, src, segundoRef, ligada, previa }: Props) {
  if (!ligada || !previa?.pedacos.length) return null;
  return <SegundoVideo videoRef={videoRef} src={src} segundoRef={segundoRef} {...previa} />;
}

function SegundoVideo({ videoRef, src, segundoRef: deFora, pedacos, caixas }: Fonte & PreviaDaParte) {
  const daqui = useRef<HTMLVideoElement>(null);
  const segundoRef = deFora ?? daqui;
  const dadosRef = useRef({ pedacos, caixas });
  dadosRef.current = { pedacos, caixas };

  useEffect(() => {
    let pulouEm: number | null = null;
    let demoraDoPulo = 0.3;
    let quadro = requestAnimationFrame(function acompanhar() {
      quadro = requestAnimationFrame(acompanhar);
      const principal = videoRef.current;
      const segundo = segundoRef.current;
      if (!principal || !segundo || !Number.isFinite(segundo.duration)) return;
      const momento = momentoDaParte(dadosRef.current.pedacos, principal.currentTime);
      if (!momento) {
        if (!segundo.paused) segundo.pause();
        segundo.style.visibility = 'hidden';
        return;
      }
      if (pulouEm !== null && !segundo.seeking) {
        demoraDoPulo = (performance.now() - pulouEm) / 1000;
        pulouEm = null;
      }
      const passo = passoDoSegundoVideo(
        momento,
        { t: principal.currentTime, parado: principal.paused || principal.seeking, velocidade: principal.playbackRate },
        { t: segundo.currentTime, buscando: segundo.seeking, duracao: segundo.duration, demoraDoPulo },
      );
      if (passo.irPara !== undefined) {
        segundo.currentTime = passo.irPara;
        pulouEm = performance.now();
      }
      if (passo.velocidade !== undefined) segundo.playbackRate = passo.velocidade;
      if (passo.tocar && segundo.paused) void segundo.play().catch(() => undefined);
      if (!passo.tocar && !segundo.paused) segundo.pause();
      segundo.style.clipPath = recorteDoAlvo(momento.pedaco.alvo, dadosRef.current.caixas);
      segundo.style.setProperty('--controles', principal.paused || principal.matches(':hover') ? '64px' : '0px');
      segundo.style.visibility = passo.mostrar ? 'visible' : 'hidden';
    });
    return () => cancelAnimationFrame(quadro);
  }, [videoRef, segundoRef]);

  return (
    <video
      ref={segundoRef}
      src={src}
      muted
      playsInline
      preload="auto"
      crossOrigin="anonymous"
      aria-hidden
      tabIndex={-1}
      data-previa-da-parte
      className="pointer-events-none invisible absolute inset-0 h-full w-full"
    />
  );
}
