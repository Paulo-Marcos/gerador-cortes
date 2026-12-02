import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { EstadoDoQuadro } from '../quadroDeFundo';
import { useQuadroDeFundo } from '../useQuadroDeFundo';

// D-1157 (pr-audit do #503): o efeito do hook é quem recaptura ao trocar a chave e quem solta
// os ouvintes ao sair. O render de servidor não roda efeitos: aqui roda o React DOM de verdade
// (como em `useFocoDoModal.test.tsx`, D-967) sobre dublês de vídeo e canvas.

const vazio = () => ({
  nodeType: 1,
  nodeName: 'DIV',
  tagName: 'DIV',
  namespaceURI: 'http://www.w3.org/1999/xhtml',
  childNodes: [],
  firstChild: null,
  addEventListener() {},
  removeEventListener() {},
});

type VideoFalso = EventTarget & {
  readyState: number;
  seeking: boolean;
  videoWidth: number;
  videoHeight: number;
};

let raiz: Root;
let video: VideoFalso;
let ctx: { drawImage: ReturnType<typeof vi.fn> };
let visto: EstadoDoQuadro[];
const global = globalThis as Record<string, unknown>;
// Refs estáveis entre renders, como os `useRef` do PlayerPanel.
const videoRef = { current: null as unknown as HTMLVideoElement };
const telaRef = { current: null as unknown as HTMLCanvasElement };

const assentar = async () => {
  for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0));
};

function carregar() {
  Object.assign(video, { readyState: 2, seeking: false, videoWidth: 1920, videoHeight: 1080 });
}

function Sonda({ chave }: { chave: string }) {
  visto.push(useQuadroDeFundo(videoRef, telaRef, chave));
  return null;
}

beforeEach(() => {
  video = Object.assign(new EventTarget(), {
    readyState: 0,
    seeking: false,
    videoWidth: 0,
    videoHeight: 0,
  });
  ctx = { drawImage: vi.fn() };
  visto = [];
  videoRef.current = video as unknown as HTMLVideoElement;
  telaRef.current = { width: 0, height: 0, getContext: () => ctx } as unknown as HTMLCanvasElement;
  global.window = globalThis;
  global.document = vazio();
  global.HTMLIFrameElement = class {};
  global.IS_REACT_ACT_ENVIRONMENT = false;
  raiz = createRoot({ ...vazio(), ownerDocument: global.document } as unknown as HTMLElement);
});

afterEach(async () => {
  raiz.unmount();
  await assentar();
  delete global.window;
  delete global.document;
  delete global.HTMLIFrameElement;
  delete global.IS_REACT_ACT_ENVIRONMENT;
});

describe('useQuadroDeFundo (D-1157)', () => {
  it('captura ao montar e acende o quadro', async () => {
    carregar();
    raiz.render(<Sonda chave="a.mp4" />);
    await assentar();
    expect(ctx.drawImage).toHaveBeenCalledTimes(1);
    expect(visto.at(-1)).toBe('pronto');
  });

  it('trocar a chave recaptura: o quadro novo, nunca o do corte anterior', async () => {
    carregar();
    raiz.render(<Sonda chave="a.mp4" />);
    await assentar();
    raiz.render(<Sonda chave="b.mp4" />);
    await assentar();
    expect(ctx.drawImage).toHaveBeenCalledTimes(2);
    expect(visto.at(-1)).toBe('pronto');
  });

  it('trocar a chave no meio da espera solta o vigia antigo', async () => {
    raiz.render(<Sonda chave="a.mp4" />);
    await assentar();
    raiz.render(<Sonda chave="b.mp4" />);
    await assentar();
    carregar();
    video.dispatchEvent(new Event('seeked'));
    await assentar();
    // Só o vigia da chave atual desenha; o da anterior já não ouve.
    expect(ctx.drawImage).toHaveBeenCalledTimes(1);
    expect(visto.at(-1)).toBe('pronto');
  });

  it('desmontar solta os ouvintes: o vídeo que carrega depois não desenha', async () => {
    raiz.render(<Sonda chave="a.mp4" />);
    await assentar();
    raiz.unmount();
    await assentar();
    carregar();
    video.dispatchEvent(new Event('seeked'));
    expect(ctx.drawImage).not.toHaveBeenCalled();
    raiz = createRoot({ ...vazio(), ownerDocument: global.document } as unknown as HTMLElement);
  });
});
