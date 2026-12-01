// D-1233 (achados da auditoria do PR #474) · o modelo de contraste dos textos sobre a aurora.
//
// 1. O modelo da D-1206 pulava em silêncio o que não conhecia: `opacity-*` num pai, um texto em
//    `text-iris` ou `text-app` (medido com a cor do pai), o hover `bg-fg/[.26]` da pílula e a
//    regra `.ap kbd`, que pinta a tecla de `poco`. O de `pilhaSobreAurora.ts` mede o que conhece
//    e REPROVA o resto; aqui ficam os dois lados, classe a classe.
// 2. O número dentro do anel do mapa ("33") não declara cor: herda a da casca. O modelo antigo
//    lançava "texto sem cor declarada", e ele ficou fora da lista. Agora é medido.
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import type { CorteDoMapa } from '@/components/ui/mapa-da-live';
import { MapaDosCortes } from '@/features/projeto-detalhe/MapaDosCortes';
import {
  COR_DA_CASCA,
  corDe,
  descrever,
  escaparRegex,
  pior,
  REGRAS_QUE_O_MODELO_CONHECE,
  regrasQuePintam,
  superficies,
  TEMAS,
  textosDo,
} from './pilhaSobreAurora';

/** O texto "x" dentro dos elementos dados (tag e atributos), de fora para dentro. */
const em = (...elementos: string[]) =>
  textosDo(elementos.map((e) => `<${e}>`).join('') + 'x' + elementos.map((e) => `</${e.split(' ')[0]}>`).reverse().join('')).find(
    (t) => t.texto === 'x',
  )!;

describe('D-1233 · o que o modelo não conhece reprova', () => {
  it.each([
    ['opacity-60 num pai', ['div class="bg-painel opacity-60"', 'p class="text-fg-2"']],
    ['mistura num pai', ['div class="mix-blend-multiply"', 'p class="text-fg"']],
    ['filtro no texto', ['p class="text-fg brightness-75"']],
    ['cor arbitrária em classe', ['p class="text-[#9196a4]"']],
    ['cor arbitrária em propriedade', ['p class="[color:rgba(255,255,255,.5)]"']],
    ['fundo arbitrário', ['div class="bg-[#ffffff]"', 'p class="text-fg"']],
    ['fundo em degradê que o modelo não conhece', ['div class="bg-gradient-to-r"', 'p class="text-fg"']],
    ['texto transparente fora do feixe', ['p class="text-transparent"']],
    ['alfa num token já translúcido', ['div class="bg-painel/50"', 'p class="text-fg"']],
    ['token que o Tailwind não tem', ['p class="text-roxo"']],
    ['cor em estado que o modelo não mede (foco)', ['a class="text-fg focus-visible:text-fg-3"']],
    ['fundo em estado que o modelo não mede (tela larga)', ['div class="md:bg-vidro"', 'p class="text-fg"']],
    ['cor posta à mão no style', ['p style="color:#9196a4"']],
    ['opacidade posta à mão no style', ['div style="opacity:.6"', 'p class="text-fg"']],
  ])('%s', (_caso, elementos) => {
    const achado = em(...elementos);
    expect(() => pior(TEMAS.escuro, achado)).toThrow();
  });
});

describe('D-1233 · o que o modelo conhece é medido como a tela pinta', () => {
  it('a cor do próprio texto vence a do pai, também fora de fg (text-iris, text-app)', () => {
    expect(corDe(em('div class="text-fg"', 'span class="text-iris"')).tokens).toEqual(['iris']);
    expect(corDe(em('div class="text-fg"', 'span class="text-app"')).tokens).toEqual(['bg']);
  });

  it('sem cor declarada, o texto herda a da casca (.ap)', () => {
    expect(COR_DA_CASCA).toBe('fg');
    expect(corDe(em('div class="bg-painel"', 'span class="num text-micro"')).tokens).toEqual(['fg']);
  });

  it('text-current e text-inherit deixam a cor do pai passar', () => {
    expect(corDe(em('div class="text-fg-2"', 'span class="text-current"')).tokens).toEqual(['fg-2']);
  });

  it('o alfa da classe entra na cor e no fundo', () => {
    expect(corDe(em('p class="text-fg/40"'))).toEqual({ tokens: ['fg'], alfa: 0.4 });
    expect(superficies(em('a class="bg-vidro-3 hover:bg-fg/[.26]"'), 'pairando')).toEqual([{ tokens: ['fg'], alfa: 0.26 }]);
  });

  it('a tecla segue a regra .ap kbd, por cima das classes sem variante', () => {
    const tecla = em('p class="bg-painel text-fg-2"', 'kbd class="bg-vidro text-fg-3"');
    expect(corDe(tecla).tokens).toEqual(['fg-2']);
    expect(superficies(tecla).map((s) => s.tokens)).toEqual([['painel'], ['poco']]);
  });

  it('a variante de atributo vale só quando o HTML traz o atributo', () => {
    const pilula = (atributo: string) =>
      em(`a class="group bg-vidro-3 aria-[current=true]:bg-feixe" ${atributo}`, 'span class="text-fg group-aria-[current=true]:text-sobre-feixe"');
    const aberta = pilula('aria-current="true"');
    expect(superficies(aberta).map((s) => s.tokens)).toEqual([['feixe-a', 'feixe-b', 'feixe-c']]);
    expect(corDe(aberta).tokens).toEqual(['sobre-feixe']);
    const fechada = pilula('');
    expect(superficies(fechada).map((s) => s.tokens)).toEqual([['vidro-3']]);
    expect(corDe(fechada).tokens).toEqual(['fg']);
  });

  it('o vidro da casca é painel; o pseudo-elemento e o desativado não pintam o texto', () => {
    expect(superficies(em('header class="cc-vidro-casca"', 'p class="text-fg"')).map((s) => s.tokens)).toEqual([['painel']]);
    expect(superficies(em('span class="before:bg-iris disabled:text-fg-off text-fg"'))).toEqual([]);
  });

  // O CodeQL (js/incomplete-sanitization) apontou o escape antigo, que só cobria `.` e `*`.
  it.each(['.ap kbd', '.a\\:b', 'a\\', '[x=1] (y)', '^$.*+?()[]{}|/-'])('o seletor %s vira literal na RegExp', (seletor) => {
    const exato = new RegExp(`^${escaparRegex(seletor)}$`);
    expect(exato.test(seletor)).toBe(true);
    expect(exato.test(`${seletor}x`)).toBe(false);
  });

  it('a barra invertida do seletor é escapada, e não engole o caractere seguinte', () => {
    expect(escaparRegex('a\\b')).toBe('a\\\\b');
    expect(new RegExp(escaparRegex('a\\b')).test('ab')).toBe(false);
  });

  it('cada regra do index.css que pinta é uma que o modelo conhece', () => {
    expect([...new Set(regrasQuePintam())].sort()).toEqual(Object.keys(REGRAS_QUE_O_MODELO_CONHECE).sort());
  });
});

// ── o número dentro do anel ──────────────────────────────────────
const corte = (n: number, inicioSeg: number): CorteDoMapa => ({
  id: `c${n}`,
  numero: n,
  nome: `Corte ${n}`,
  inicioSeg,
  fimSeg: inicioSeg + 600,
  estado: 'proposto',
});

describe('D-1233 · o número dentro do anel do mapa', () => {
  // A casca em volta: é dela que o número herda a cor.
  const html = renderToStaticMarkup(
    <div className="ap">
      <MapaDosCortes duracaoSeg={3600} cortes={[corte(1, 0), corte(2, 1200)]} abertoId={undefined} onAbrir={() => {}} prontos={0} fires={0} />
    </div>,
  );
  const numero = textosDo(html).filter((t) => t.texto === '33' && t.pais.some((p) => p.includes('num')));

  it('o teste acha o número no anel, sem cor própria', () => {
    expect(numero).toHaveLength(1);
    expect(descrever(numero[0])).toBe('33: fg sobre painel');
  });

  it.each(Object.entries(TEMAS))('passa 4,5:1 com qualquer capa no tema %s', (_nome, t) => {
    expect(pior(t, numero[0]), descrever(numero[0])).toBeGreaterThanOrEqual(4.5);
  });
});
