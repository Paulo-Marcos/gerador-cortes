import { useCallback, useEffect, useRef, type RefObject } from 'react';
import type WaveSurfer from 'wavesurfer.js';
import { limitar } from '@/lib/limitar';
import { centrarEm, foiSalto, medirEixo, queryShadow } from './eixoDaOnda';

// A agulha segue o vídeo A CADA QUADRO, lendo o tempo do próprio player. O `timeupdate` avisa
// umas quatro vezes por segundo: a 2,5× a agulha andava em degraus de 0,6 s, atrás do som.

const MARGEM_PX = 16;

/** O instante do player no eixo da onda (segundos do áudio desenhado). */
export interface LeituraDoPlayer {
  segundos: number;
  tocando: boolean;
}

interface Opcoes {
  containerRef: RefObject<HTMLElement | null>;
  /** `null` enquanto a onda não tem duração. */
  lerOnda: () => WaveSurfer | null;
  lerPlayer: () => LeituraDoPlayer;
  /** Falso: sem player para ler, quem chama `acompanhar` é a tela. */
  aCadaQuadro?: boolean;
  /**
   * A rolagem feita à mão vale mesmo com o vídeo tocando: a onda só volta a seguir quando a
   * agulha reaparece na vista, o vídeo salta ou o play recomeça.
   */
  respeitarAMao?: boolean;
  /**
   * A onda abre no instante do vídeo, mesmo que ele já estivesse lá quando ela ficou pronta (o
   * salto teria passado sem ninguém ver). Falso: a tela escolhe onde ela abre.
   */
  abrirNoVideo?: boolean;
  /** Depois de mover a agulha, o que é próprio de cada tela. */
  aoMover?: (agulha: HTMLElement, segundos: number, fracao: number) => void;
}

interface Leitura extends LeituraDoPlayer {
  onda: WaveSurfer;
  em: number;
  rolagem: number;
}

export function useAgulhaDaOnda(opcoes: Opcoes) {
  const atual = useRef(opcoes);
  atual.current = opcoes;
  const anterior = useRef<Leitura | null>(null);
  const solta = useRef(false);
  // Guardada: procurá-la no shadow a cada quadro seria varrê-lo 60 vezes por segundo.
  const agulhaRef = useRef<{ onda: WaveSurfer; agulha: HTMLElement } | null>(null);

  /** Sem alvo, vai à agulha e volta a segui-la. Com alvo (o zoom), quem seguia segue e quem soltou fica. */
  const centrar = useCallback((segundos?: number) => {
    const { containerRef, lerOnda, lerPlayer } = atual.current;
    const eixo = medirEixo(containerRef.current, lerOnda());
    if (!eixo) return;
    centrarEm(eixo, segundos ?? lerPlayer().segundos);
    if (segundos === undefined) solta.current = false;
    // Fomos nós que rolamos: sem anotar, o próximo quadro tomaria isto pela mão do operador.
    if (anterior.current) anterior.current.rolagem = eixo.rolador.scrollLeft;
  }, []);

  /**
   * Leva a vista ao começo de um trecho e solta a onda, como rolar à mão. Se o vídeo já está
   * nele (clicar no trecho também busca o ponto), vai à agulha.
   */
  const mostrar = useCallback(
    (inicio: number, fim = inicio) => {
      const { segundos } = atual.current.lerPlayer();
      if (segundos > inicio && segundos < fim) return centrar();
      centrar(inicio);
      solta.current = true;
    },
    [centrar],
  );

  const acompanhar = useCallback(() => {
    const { containerRef, lerOnda, lerPlayer, respeitarAMao = false, abrirNoVideo = true, aoMover } = atual.current;
    const onda = lerOnda();
    const duracao = onda?.getDuration() ?? 0;
    if (!onda || duracao <= 0) return;
    if (agulhaRef.current?.onda !== onda || !agulhaRef.current.agulha.isConnected) {
      const achada = queryShadow(containerRef.current, '.cursor');
      agulhaRef.current = achada && { onda, agulha: achada };
    }
    const agulha = agulhaRef.current?.agulha;
    if (!agulha) return;

    const { segundos, tocando } = lerPlayer();
    const fracao = limitar(segundos / duracao, 0, 1);
    // Compara com o DOM, e não com o último valor escrito: o wavesurfer também move a agulha.
    const left = `${fracao * 100}%`;
    if (agulha.style.left !== left) agulha.style.left = left;
    aoMover?.(agulha, segundos, fracao);

    const prev = anterior.current?.onda === onda ? anterior.current : null;
    const em = performance.now();
    const passou = prev && (prev.tocando || tocando) ? (em - prev.em) / 1000 : 0;
    const saltou = prev ? foiSalto(segundos - prev.segundos, passou) : abrirNoVideo;
    const leitura = { onda, segundos, tocando, em, rolagem: prev?.rolagem ?? 0 };
    anterior.current = leitura;
    // Parado e sem salto, a rolagem é do operador.
    if (!saltou && !tocando) return;

    const eixo = medirEixo(containerRef.current, onda);
    if (!eixo) return;
    const { rolador, pxPorSegundo } = eixo;
    const px = fracao * duracao * pxPorSegundo;
    const aVista =
      px >= rolador.scrollLeft + MARGEM_PX && px <= rolador.scrollLeft + rolador.clientWidth - MARGEM_PX;

    if (saltou || aVista || !prev?.tocando) solta.current = false;
    else if (respeitarAMao && Math.abs(rolador.scrollLeft - prev.rolagem) > 1) solta.current = true;

    if (saltou || (!aVista && !solta.current)) centrarEm(eixo, fracao * duracao);
    leitura.rolagem = rolador.scrollLeft;
  }, []);

  const { aCadaQuadro = true } = opcoes;
  useEffect(() => {
    if (!aCadaQuadro) return;
    let quadro = 0;
    const passo = () => {
      quadro = requestAnimationFrame(passo);
      acompanhar();
    };
    quadro = requestAnimationFrame(passo);
    return () => cancelAnimationFrame(quadro);
  }, [aCadaQuadro, acompanhar]);

  return { acompanhar, centrar, mostrar };
}
