import type { RefObject } from 'react';
import type WaveSurfer from 'wavesurfer.js';
import type { Desvio } from '@/types/models';
import { imagemDaFaixaUrl } from '../api/faixaDeQuadros';
import { trechoSobAgulha } from './agulhaDaOnda';
import { TiraDeQuadros, type EstadoDaFaixa } from './TiraDeQuadros';
import { useFaixaDeQuadros, useVistaDaOnda } from './useFaixaDeQuadros';

// D-1159 (DIRECAO §7.3): a filmstrip da linha do tempo do editor, entre a régua de
// cima e a onda. Busca o plano da faixa, segue a vista da onda e entrega à tira.

interface Props {
  corteId: string;
  /** A versão da janela gravada que a onda mostra (o endereço dos picos). */
  janelaDaOnda: string;
  audioOffsetSec: number;
  desvios: Desvio[];
  currentTime: number;
  /** A onda do `Waveform`; a faixa só lê a vista dela depois do "ready". */
  ondaRef: RefObject<WaveSurfer | null>;
  ondaPronta: boolean;
  onSeek: (seg: number) => void;
}

export function FaixaDeQuadros({
  corteId,
  janelaDaOnda,
  audioOffsetSec,
  desvios,
  currentTime,
  ondaRef,
  ondaPronta,
  onSeek,
}: Props) {
  const faixa = useFaixaDeQuadros(corteId, janelaDaOnda);
  const vista = useVistaDaOnda(ondaRef, ondaPronta);
  const plano = faixa.data;
  const estado: EstadoDaFaixa = plano ? 'pronta' : faixa.isError ? 'erro' : 'carregando';
  return (
    <TiraDeQuadros
      estado={estado}
      plano={plano}
      imagemUrl={plano && imagemDaFaixaUrl(corteId, plano.versao)}
      vista={vista}
      audioOffsetSec={audioOffsetSec}
      desvios={desvios}
      sobAgulha={trechoSobAgulha(desvios, currentTime)}
      onSeek={onSeek}
    />
  );
}
