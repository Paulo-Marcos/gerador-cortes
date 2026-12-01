import { describe, expect, it, vi } from 'vitest';
import {
  LARGURA_DO_QUADRO,
  capturarQuadro,
  estadoDaChave,
  vigiarQuadroDeFundo,
  type TelaDoQuadro,
  type VideoDoPalco,
} from '../quadroDeFundo';

// D-1157 (DIRECAO §7.3, §3.6): o palco centra o quadro sobre uma imagem PARADA do mesmo
// quadro, desfocada. A captura é uma por corte; o que falhar deixa o fundo liso de hoje e
// nunca encosta na reprodução. O ambiente dos testes não tem canvas: vídeo e tela são dublês.

function videoFalso(campos: Partial<VideoDoPalco> = {}): VideoDoPalco {
  return Object.assign(new EventTarget(), {
    readyState: 0,
    seeking: false,
    videoWidth: 0,
    videoHeight: 0,
    ...campos,
  });
}

function carregar(video: VideoDoPalco) {
  Object.assign(video, { readyState: 2, videoWidth: 1920, videoHeight: 1080 });
}

function telaFalsa(ctx: { drawImage: ReturnType<typeof vi.fn> } | null = { drawImage: vi.fn() }) {
  const tela = { width: 300, height: 150, getContext: vi.fn(() => ctx) };
  return { tela: tela as unknown as TelaDoQuadro, ctx };
}

describe('capturarQuadro (D-1157)', () => {
  it('vídeo sem quadro ainda (só metadados): espera, sem desenhar', () => {
    const { tela, ctx } = telaFalsa();
    expect(capturarQuadro(videoFalso({ readyState: 1, videoWidth: 1920, videoHeight: 1080 }), tela)).toBe('esperando');
    expect(ctx?.drawImage).not.toHaveBeenCalled();
  });

  it('no meio da busca para o início do corte: espera o quadro certo', () => {
    const { tela, ctx } = telaFalsa();
    const video = videoFalso({ seeking: true });
    carregar(video);
    expect(capturarQuadro(video, tela)).toBe('esperando');
    expect(ctx?.drawImage).not.toHaveBeenCalled();
  });

  it('com quadro: desenha uma miniatura de 64 px na proporção do vídeo', () => {
    const { tela, ctx } = telaFalsa();
    const video = videoFalso();
    carregar(video);
    expect(capturarQuadro(video, tela)).toBe('pronto');
    expect(tela.width).toBe(LARGURA_DO_QUADRO);
    expect(tela.height).toBe(36);
    expect(ctx?.drawImage).toHaveBeenCalledWith(video, 0, 0, 64, 36);
  });

  it('sem contexto 2D: falha, e o palco fica com o fundo liso', () => {
    const { tela } = telaFalsa(null);
    const video = videoFalso();
    carregar(video);
    expect(capturarQuadro(video, tela)).toBe('falhou');
  });

  it('drawImage que lança (navegador recusou o quadro): falha sem propagar', () => {
    const { tela } = telaFalsa({
      drawImage: vi.fn(() => {
        throw new DOMException('recusado', 'SecurityError');
      }),
    });
    const video = videoFalso();
    carregar(video);
    expect(capturarQuadro(video, tela)).toBe('falhou');
  });
});

describe('vigiarQuadroDeFundo (D-1157)', () => {
  it('vídeo já carregado ao abrir o corte: captura na hora', () => {
    const { tela } = telaFalsa();
    const video = videoFalso();
    carregar(video);
    const aoMudar = vi.fn();
    vigiarQuadroDeFundo(video, tela, aoMudar);
    expect(aoMudar).toHaveBeenCalledWith('pronto');
  });

  it('vídeo ainda não carregado: captura quando a busca do início do corte termina', () => {
    const { tela, ctx } = telaFalsa();
    const video = videoFalso();
    const aoMudar = vi.fn();
    vigiarQuadroDeFundo(video, tela, aoMudar);
    expect(aoMudar).not.toHaveBeenCalled();

    // `loadeddata` chega com a busca do `loadedmetadata` em curso: não é o quadro do corte.
    carregar(video);
    video.seeking = true;
    video.dispatchEvent(new Event('loadeddata'));
    expect(aoMudar).not.toHaveBeenCalled();

    video.seeking = false;
    video.dispatchEvent(new Event('seeked'));
    expect(aoMudar).toHaveBeenCalledWith('pronto');
    expect(ctx?.drawImage).toHaveBeenCalledTimes(1);
  });

  it('uma captura por corte: tocar e buscar depois não redesenha', () => {
    const { tela, ctx } = telaFalsa();
    const video = videoFalso();
    carregar(video);
    const aoMudar = vi.fn();
    vigiarQuadroDeFundo(video, tela, aoMudar);
    for (const tipo of ['timeupdate', 'seeked', 'loadeddata', 'seeked']) {
      video.dispatchEvent(new Event(tipo));
    }
    expect(ctx?.drawImage).toHaveBeenCalledTimes(1);
    expect(aoMudar).toHaveBeenCalledTimes(1);
  });

  it('erro do vídeo: falha e para de ouvir', () => {
    const { tela, ctx } = telaFalsa();
    const video = videoFalso();
    const aoMudar = vi.fn();
    vigiarQuadroDeFundo(video, tela, aoMudar);
    video.dispatchEvent(new Event('error'));
    expect(aoMudar).toHaveBeenCalledWith('falhou');
    carregar(video);
    video.dispatchEvent(new Event('seeked'));
    expect(ctx?.drawImage).not.toHaveBeenCalled();
    expect(aoMudar).toHaveBeenCalledTimes(1);
  });

  it('trocar de corte no meio da espera: o vigia antigo não desenha mais', () => {
    const { tela, ctx } = telaFalsa();
    const video = videoFalso();
    const aoMudar = vi.fn();
    const soltar = vigiarQuadroDeFundo(video, tela, aoMudar);
    soltar();
    carregar(video);
    video.dispatchEvent(new Event('seeked'));
    expect(ctx?.drawImage).not.toHaveBeenCalled();
    expect(aoMudar).not.toHaveBeenCalled();
  });
});

describe('estadoDaChave (D-1157)', () => {
  it('a captura vale só para o corte em que foi feita', () => {
    const guardado = { chave: 'a.mp4|10', estado: 'pronto' as const };
    expect(estadoDaChave(guardado, 'a.mp4|10')).toBe('pronto');
    // Trocou de corte: fundo liso até a captura nova, nunca o quadro do corte anterior.
    expect(estadoDaChave(guardado, 'b.mp4|0')).toBe('esperando');
    expect(estadoDaChave(null, 'a.mp4|10')).toBe('esperando');
  });
});
