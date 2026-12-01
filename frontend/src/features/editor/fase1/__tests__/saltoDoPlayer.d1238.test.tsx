import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Desvio } from '@/types/models';
import { assentar } from '../../__tests__/domMinimo';
import { montarComFoco, No } from '../../__tests__/domComFoco';
import { PlayerPanel } from '../PlayerPanel';

// D-1238: o "sem cortes" (smartPlay) do player pula o trecho que sai. Pulava para o fim
// do PRIMEIRO trecho da lista que continha o instante: com o de dentro listado antes, o
// vídeo caía dentro do de fora e tocava um pedaço do que o render corta até o próximo
// `timeupdate`. O teste monta o painel de verdade e dispara o `timeupdate` do <video>.

type Ouvinte = () => void;
type Video = No & { currentTime: number; paused: boolean; ouvintes: Map<string, Ouvinte[]> };

const LARGO = { inicio_hms: '00:00:10', fim_hms: '00:00:40', motivo: '' } as Desvio;
const DE_DENTRO = { inicio_hms: '00:00:20', fim_hms: '00:00:25', motivo: '' } as Desvio;

let limpar: (() => Promise<void>) | null = null;
afterEach(async () => {
  await limpar?.();
  limpar = null;
  vi.restoreAllMocks();
});

async function montarPlayer(desvios: Desvio[]) {
  // Guarda só os ouvintes do painel. O React também ouve o `timeupdate` da mídia, mas
  // registra com o terceiro argumento (`capture`); o efeito do painel passa dois.
  vi.spyOn(No.prototype, 'addEventListener').mockImplementation(function (this: No, ...args: unknown[]) {
    const [tipo, ouvinte, opcoes] = args;
    if (opcoes !== undefined) return;
    const no = this as Video;
    no.ouvintes ??= new Map();
    no.ouvintes.set(String(tipo), [...(no.ouvintes.get(String(tipo)) ?? []), ouvinte as Ouvinte]);
  });
  const montagem = montarComFoco(<PlayerPanel src="v.mp4" inicioSeg={0} fimSeg={100} desvios={desvios} smartPlay />);
  limpar = montagem.limpar;
  await assentar();
  return montagem.documento.body.achar((no) => no.nodeName === 'VIDEO') as Video;
}

function tocarEm(video: Video, segundo: number) {
  video.paused = false;
  video.currentTime = segundo;
  for (const ouvinte of video.ouvintes.get('timeupdate') ?? []) ouvinte();
}

describe('o "sem cortes" pula até onde o render volta (D-1238)', () => {
  it('no de dentro listado antes do de fora, pula até o fim do de fora', async () => {
    const video = await montarPlayer([DE_DENTRO, LARGO]);
    tocarEm(video, 22);
    expect(video.currentTime).toBe(40);
  });

  it('em dois que se encostam, pula os dois de uma vez', async () => {
    const video = await montarPlayer([
      { inicio_hms: '00:00:10', fim_hms: '00:00:20', motivo: '' } as Desvio,
      { inicio_hms: '00:00:20', fim_hms: '00:00:30', motivo: '' } as Desvio,
    ]);
    tocarEm(video, 15);
    expect(video.currentTime).toBe(30);
  });

  it('fora dos trechos, não mexe no tempo', async () => {
    const video = await montarPlayer([DE_DENTRO, LARGO]);
    tocarEm(video, 50);
    expect(video.currentTime).toBe(50);
  });
});
