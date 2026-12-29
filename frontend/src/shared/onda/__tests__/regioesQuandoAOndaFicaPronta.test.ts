import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import EventEmitter from 'wavesurfer.js/dist/event-emitter.js';
import { criarRegioes } from '../criarRegioes';

// O plugin de regiões DE VERDADE, com uma onda falsa. Desde a 8.1.4 do wavesurfer, quando o
// áudio fica pronto o plugin pede os canais dele a cada região que já existe. A onda reduzida
// que `criarRegioes` entrega às regiões não respondia, e o carregamento do áudio falhava.

/** Só o que o plugin usa de um elemento. */
class Elemento {
  style: Record<string, string> = {};
  parentElement: Elemento | null = null;
  setAttribute = () => undefined;
  addEventListener = () => undefined;
  removeEventListener = () => undefined;
  querySelector = () => null;
  getBoundingClientRect = () => ({ left: 0, right: 0, width: 0 });
  remove = () => void (this.parentElement = null);
  appendChild(filho: Elemento) {
    filho.parentElement = this;
    return filho;
  }
}

class OndaFalsa extends EventEmitter<Record<string, unknown[]>> {
  audio: { numberOfChannels: number } | null = null;
  wrapper = new Elemento();
  getDuration = () => 480;
  getDecodedData = () => this.audio;
  getWrapper = () => this.wrapper;
  getWidth = () => 900;
  getScroll = () => 0;
  ficarPronta(canais: number) {
    this.audio = { numberOfChannels: canais };
    this.emit('ready', this.getDuration());
  }
}

let onda: OndaFalsa;
let regioes: ReturnType<typeof criarRegioes>;

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal('document', { createElement: () => new Elemento() });
  vi.stubGlobal('HTMLElement', Elemento);
  vi.stubGlobal('Node', Elemento);
  vi.stubGlobal('matchMedia', () => ({ matches: false }));
  onda = new OndaFalsa();
  regioes = criarRegioes();
  (regioes as unknown as { _init: (onda: unknown) => void })._init(onda);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it('a região criada antes de o áudio ficar pronto continua no lugar', () => {
  const trecho = regioes.addRegion({ start: 120, end: 240 });

  expect(() => onda.ficarPronta(2)).not.toThrow();

  expect(trecho.element!.style.left).toBe('25%');
  expect(trecho.element!.style.right).toBe('50%');
});

it('recarregar o áudio com a região na tela não falha', () => {
  onda.ficarPronta(1);
  regioes.addRegion({ start: 120, end: 240 });

  expect(() => onda.ficarPronta(1)).not.toThrow();
});

it('a região de um canal só se ajusta aos canais do áudio que chegou', () => {
  const trecho = regioes.addRegion({ start: 120, end: 240, channelIdx: 1 });

  onda.ficarPronta(2);

  expect(trecho.element!.style.top).toBe('50%');
  expect(trecho.element!.style.height).toBe('50%');
});
