import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, describe, expect, it } from 'vitest';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { TamanhoDoVideo } from '../TamanhoDoVideo';

// A Revisão dizia "1920×1080 · 29.97fps · h264" de qualquer arquivo, até de um 640×360 a 24 fps.

class VideoDeMentira extends EventTarget {
  videoWidth = 0;
  videoHeight = 0;
  medir(largura: number, altura: number, evento = 'loadedmetadata') {
    this.videoWidth = largura;
    this.videoHeight = altura;
    this.dispatchEvent(new Event(evento));
  }
}

let tela: ReturnType<typeof montarComElementos> | undefined;
afterEach(() => tela?.limpar());

async function abrir(video: VideoDeMentira) {
  const montada = montarComElementos(
    <TamanhoDoVideo videoRef={{ current: video as unknown as HTMLVideoElement }} src="/a.mp4" />,
  );
  tela = montada;
  await assentar();
  return montada;
}

describe('o tamanho do vídeo final', () => {
  it('a Revisão mostra a medida, e não um texto fixo', () => {
    const revisao = readFileSync(resolve(__dirname, '../FinalReviewPage.tsx'), 'utf8');
    expect(revisao).toContain('<TamanhoDoVideo videoRef={videoRef} src={src} />');
    expect(revisao).not.toMatch(/\d{3,4}×\d{3,4}|\d+fps|h264/);
  });

  it('é o do arquivo aberto, e nada antes de ele carregar', async () => {
    const video = new VideoDeMentira();
    const tela = await abrir(video);
    expect(tela.texto()).toBe('');

    video.medir(640, 360);
    await assentar();
    expect(tela.texto()).toBe('640×360');
  });

  it('já carregado quando a tela monta, aparece sem esperar evento', async () => {
    const video = new VideoDeMentira();
    video.medir(1920, 1080);
    const tela = await abrir(video);
    expect(tela.texto()).toBe('1920×1080');
  });

  it('some quando o corte troca, até o próximo carregar', async () => {
    const video = new VideoDeMentira();
    video.medir(1920, 1080);
    const tela = await abrir(video);
    video.medir(0, 0, 'emptied');
    await assentar();
    expect(tela.texto()).toBe('');
  });
});
