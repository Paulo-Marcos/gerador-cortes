import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import EventEmitter from 'wavesurfer.js/dist/event-emitter.js';
import { criarRegioes } from '../criarRegioes';

// O arrasto de um trecho com o plugin de regiões DE VERDADE: só a onda e o DOM são falsos.
// Na versão 8 do wavesurfer a região passou a andar com a rolagem da onda, e com o mouse
// parado o trecho a remover crescia sozinho. Nenhum teste via, porque todos fingiam o plugin.

type Ouvinte = (evento: unknown) => void;

/** O que o plugin pede de quem recebe eventos: um elemento ou a janela. */
class Alvo {
  ouvintes = new Map<string, Set<Ouvinte>>();
  addEventListener = (tipo: string, ouvinte: Ouvinte) => {
    if (!this.ouvintes.has(tipo)) this.ouvintes.set(tipo, new Set());
    this.ouvintes.get(tipo)!.add(ouvinte);
  };
  removeEventListener = (tipo: string, ouvinte: Ouvinte) => void this.ouvintes.get(tipo)?.delete(ouvinte);
  disparar = (tipo: string, evento: object = {}) => [...(this.ouvintes.get(tipo) ?? [])].forEach((ouvinte) => ouvinte(evento));
  quantos = () => [...this.ouvintes.values()].reduce((soma, deste) => soma + deste.size, 0);
}

class Elemento extends Alvo {
  style: Record<string, string> = {};
  atributos = new Map<string, string>();
  filhos: Elemento[] = [];
  parentElement: Elemento | null = null;
  caixa = () => ({ left: 0, right: 0, width: 0 });
  setAttribute = (nome: string, valor: string) => void this.atributos.set(nome, valor);
  appendChild(filho: Elemento) {
    filho.remove();
    filho.parentElement = this;
    this.filhos.push(filho);
    return filho;
  }
  removeChild = (filho: Elemento) => filho.remove();
  remove() {
    if (this.parentElement) this.parentElement.filhos = this.parentElement.filhos.filter((f) => f !== this);
    this.parentElement = null;
  }
  querySelector = () => null;
  getBoundingClientRect() {
    // Uma região não tem caixa própria: ela sai do `left` e do `right` dentro da onda.
    const pai = this.parentElement;
    if (!this.style.left?.endsWith('%') || !this.style.right?.endsWith('%') || !pai) return this.caixa();
    const { left, width } = pai.getBoundingClientRect() as { left: number; width: number };
    const de = left + (Number.parseFloat(this.style.left) / 100) * width;
    const ate = left + width - (Number.parseFloat(this.style.right) / 100) * width;
    return { left: de, right: ate, width: ate - de };
  }
  get clientWidth() {
    return this.getBoundingClientRect().width;
  }
}

const DURACAO = 480;
const PX_POR_SEG = 50;
const VISTA = 900;

/** A onda: 480 s a 50 px por segundo numa vista de 900 px. Rolar avisa, como a de verdade. */
class OndaFalsa extends EventEmitter<Record<string, unknown[]>> {
  rolagem = 0;
  rolagens = 0;
  scroller: Elemento & { scrollLeft?: number; scrollWidth?: number };
  wrapper = new Elemento();
  plugins: { _init: (onda: unknown) => void; destroy: () => void }[] = [];
  constructor() {
    super();
    const largura = DURACAO * PX_POR_SEG;
    this.scroller = new Elemento();
    this.scroller.caixa = () => ({ left: 0, right: VISTA, width: VISTA });
    this.scroller.scrollWidth = largura;
    Object.defineProperty(this.scroller, 'scrollLeft', {
      get: () => this.rolagem,
      set: (px: number) => {
        this.rolagem = px;
        this.rolagens += 1;
      },
    });
    this.wrapper.caixa = () => ({ left: -this.rolagem, right: largura - this.rolagem, width: largura });
    this.scroller.appendChild(this.wrapper);
  }
  avisada = 0;
  /** O navegador avisa a rolagem no quadro seguinte, e só quando ela mudou. */
  quadro() {
    if (this.rolagem === this.avisada) return;
    this.avisada = this.rolagem;
    const [de, ate] = [this.rolagem, this.rolagem + VISTA];
    this.emit('scroll', de / PX_POR_SEG, ate / PX_POR_SEG, de, ate);
  }
  registerPlugin(plugin: (typeof this.plugins)[number]) {
    this.plugins.push(plugin);
    plugin._init(this);
    // O contêiner das regiões ocupa a onda inteira.
    const regioes = this.wrapper.filhos[0];
    regioes.caixa = () => this.wrapper.caixa();
  }
  getDuration = () => DURACAO;
  getDecodedData = () => undefined;
  getWrapper = () => this.wrapper;
  getWidth = () => VISTA;
  getScroll = () => this.rolagem;
  quantosOuvintes = () => Object.values((this as unknown as { listeners: Record<string, Set<unknown>> }).listeners).reduce((s, l) => s + l.size, 0);
}

let janela: Alvo;
let documento: Alvo & { createElement?: () => Elemento; createTextNode?: () => Elemento };
let onda: OndaFalsa;
let regioes: ReturnType<typeof criarRegioes>;

beforeEach(() => {
  vi.useFakeTimers();
  janela = new Alvo();
  documento = new Alvo();
  documento.createElement = () => new Elemento();
  vi.stubGlobal('window', janela);
  vi.stubGlobal('document', documento);
  vi.stubGlobal('Node', Elemento);
  vi.stubGlobal('HTMLElement', Elemento);
  vi.stubGlobal('matchMedia', () => ({ matches: false }));
  onda = new OndaFalsa();
  regioes = criarRegioes();
  onda.registerPlugin(regioes as unknown as (typeof onda.plugins)[number]);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

/** Um trecho de 130 a 136 s, com a vista começando em 125 s. */
function trechoNaVista() {
  const trecho = regioes.addRegion({ id: 'desvio-0', start: 130, end: 136, drag: true, resize: true });
  onda.rolagem = 125 * PX_POR_SEG;
  onda.rolagens = 0;
  vi.runAllTimers();
  return trecho;
}

const elementoDe = (trecho: { element?: unknown }) => trecho.element as Elemento;
const alca = (trecho: { element?: unknown }, lado: 'left' | 'right') =>
  elementoDe(trecho).filhos.find((f) => f.atributos.get('part')?.includes(`region-handle-${lado}`))!;
const ponteiro = (clientX: number) => ({ button: 0, pointerId: 1, clientX, clientY: 10, preventDefault() {}, stopPropagation() {} });

const apertar = (em: Elemento, x: number) => em.disparar('pointerdown', ponteiro(x));
const mover = (x: number) => janela.disparar('pointermove', ponteiro(x));
const soltar = (x: number) => janela.disparar('pointerup', ponteiro(x));
const tempos = (trecho: { start: number; end: number }) => [trecho.start, trecho.end].map((t) => Math.round(t * 1000) / 1000);

describe('o trecho anda com o mouse, e só com o mouse', () => {
  it('puxar a borda do fim 50 px dá 1 s, e avisa uma vez, ao soltar', () => {
    const trecho = trechoNaVista();
    const avisos: number[][] = [];
    regioes.on('region-updated', (r) => void avisos.push(tempos(r)));

    apertar(alca(trecho, 'right'), 550);
    mover(575);
    mover(600);
    expect(avisos).toEqual([]);
    soltar(600);

    expect(avisos).toEqual([[130, 137]]);
  });

  it('puxar a borda do início 25 px para trás dá meio segundo', () => {
    const trecho = trechoNaVista();
    apertar(alca(trecho, 'left'), 250);
    mover(225);
    soltar(225);
    expect(tempos(trecho)).toEqual([129.5, 136]);
  });

  it('mover o trecho inteiro guarda a duração', () => {
    const trecho = trechoNaVista();
    apertar(elementoDe(trecho), 400);
    mover(500);
    soltar(500);
    expect(tempos(trecho)).toEqual([132, 138]);
  });

  it.each(['borda', 'trecho inteiro'])('com %s na mão e o mouse parado, a onda rolar não mexe nos tempos', (oque) => {
    const trecho = trechoNaVista();
    apertar(oque === 'borda' ? alca(trecho, 'right') : elementoDe(trecho), 500);
    mover(550);
    const naMao = tempos(trecho);

    // O editor recentra a onda na agulha enquanto o vídeo toca.
    onda.rolagem += 200;
    onda.quadro();
    expect(tempos(trecho)).toEqual(naMao);

    mover(560);
    soltar(560);
    expect(tempos(trecho)).toEqual(oque === 'borda' ? [130, 137.2] : [131.2, 137.2]);
  });

  it.each(['borda', 'trecho inteiro'])('segurar %s além da beira da vista não faz o trecho correr sozinho', (oque) => {
    const trecho = trechoNaVista();
    apertar(oque === 'borda' ? alca(trecho, 'right') : elementoDe(trecho), 540);
    mover(940);
    const naMao = tempos(trecho);
    expect(naMao).toEqual(oque === 'borda' ? [130, 144] : [138, 144]);

    const rolagens = onda.rolagens;
    for (let i = 0; i < 40; i += 1) onda.quadro();

    expect(tempos(trecho)).toEqual(naMao);
    expect(onda.rolagens).toBe(rolagens);
  });

  it.each(['right', 'left'] as const)('puxar a borda (%s) além da vista e voltar a deixa sob o mouse', (lado) => {
    const trecho = trechoNaVista();
    const [de, fora, volta] = lado === 'right' ? [550, 1100, 700] : [250, -200, 100];
    apertar(alca(trecho, lado), de);
    mover(fora);
    onda.quadro();
    mover(volta);
    soltar(volta);

    expect(onda.rolagens).toBe(0);
    const caixa = elementoDe(trecho).getBoundingClientRect();
    expect(caixa[lado]).toBeCloseTo(volta, 5);
  });

  it('empurrar o trecho contra o fim do áudio para na beira, sem encolher', () => {
    const trecho = regioes.addRegion({ id: 'desvio-0', start: 470, end: 476, drag: true, resize: true });
    onda.rolagem = 465 * PX_POR_SEG;
    vi.runAllTimers();
    apertar(elementoDe(trecho), 300);
    mover(800);
    soltar(800);
    expect(tempos(trecho)).toEqual([474, 480]);
  });
});

describe('o clique e a trava', () => {
  it('clicar sem arrastar avisa o clique e não mexe nos tempos', () => {
    const trecho = trechoNaVista();
    const clicados: string[] = [];
    const mudados: string[] = [];
    regioes.on('region-clicked', (r) => void clicados.push(r.id));
    regioes.on('region-updated', (r) => void mudados.push(r.id));

    apertar(elementoDe(trecho), 400);
    soltar(400);
    elementoDe(trecho).disparar('click');

    expect([clicados, mudados, tempos(trecho)]).toEqual([['desvio-0'], [], [130, 136]]);
  });

  it('travado, o trecho não tem alça nem anda', () => {
    const trecho = regioes.addRegion({ id: 'desvio-0', start: 130, end: 136, drag: false, resize: false });
    onda.rolagem = 125 * PX_POR_SEG;
    vi.runAllTimers();
    expect(alca(trecho, 'right')).toBeUndefined();
    apertar(elementoDe(trecho), 400);
    mover(500);
    soltar(500);
    expect(tempos(trecho)).toEqual([130, 136]);
  });
});

describe('sem sobra ao fechar', () => {
  it('destruir no meio do arrasto solta tudo o que ouvia a janela, o documento e a onda', () => {
    const antes = onda.quantosOuvintes();
    const trecho = trechoNaVista();
    apertar(alca(trecho, 'right'), 550);
    mover(600);
    expect(janela.quantos()).toBeGreaterThan(0);

    regioes.destroy();
    vi.runAllTimers();

    expect([janela.quantos(), documento.quantos(), regioes.getRegions()]).toEqual([0, 0, []]);
    expect(onda.quantosOuvintes()).toBe(0);
    expect(antes).toBeGreaterThan(0);
  });

  it('redesenhar as regiões não acumula ouvintes', () => {
    trechoNaVista();
    const umaVez = onda.quantosOuvintes();
    for (let i = 0; i < 20; i += 1) {
      regioes.clearRegions();
      trechoNaVista();
    }
    expect(onda.quantosOuvintes()).toBe(umaVez);
    expect(regioes.getRegions()).toHaveLength(1);
  });
});
