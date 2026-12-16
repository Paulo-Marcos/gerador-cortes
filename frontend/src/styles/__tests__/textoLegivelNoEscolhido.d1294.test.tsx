// D-1294: dois defeitos que só apareceram com a tela montada.
//
// O texto secundário (`fg-3`) media 4,27:1 no cartão escolhido da Ardósia, e menos ainda num
// menu; a IDENTIDADE (§6) pede 4,5 nos três temas. E o selo "da IA · conferida" saía
// "·daIA·conferida": o `.num` aperta o espaço da letra de máquina, e o trecho em Barlow
// dentro dele herdava o aperto. Os dois se leem aqui no CSS que o Tailwind monta.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import postcss, { type Rule } from 'postcss';
import { renderToStaticMarkup } from 'react-dom/server';
import tailwindcss from 'tailwindcss';
import { beforeAll, describe, expect, it } from 'vitest';
import config from '../../../tailwind.config';
import { CartaoDeOpcao } from '@/components/ui/cartao-de-opcao';
import { GrupoDeRadio } from '@/components/ui/radio';
import { SeloDaOrigem } from '@/features/editor/fase2/CenaComOrigem';
import { contraste, sobre, TEMAS, type Rgb } from './pilhaSobreAurora';

const PISO = 4.5;
const entrada = readFileSync(resolve(__dirname, '../../index.css'), 'utf-8').replace(/@import[^;]+;/g, '');
const regras: Rule[] = [];

const cartoes = renderToStaticMarkup(
  <GrupoDeRadio aria-label="Tema" value="a" onValueChange={() => {}}>
    <CartaoDeOpcao value="a" titulo="A" descricao="Tipografia: atual" />
    <CartaoDeOpcao value="b" titulo="B" descricao="Tipografia: atual" />
  </GrupoDeRadio>,
);
const selo = renderToStaticMarkup(
  <div className="num">
    <SeloDaOrigem origem="conferida" />
  </div>,
);

beforeAll(async () => {
  const content = [{ raw: `${cartoes}${selo}<i class="bg-iris-suave text-fg-3"></i>`, extension: 'html' }];
  const { root } = await postcss([tailwindcss({ ...config, content })]).process(entrada, { from: undefined });
  root.walkRules((r) => void regras.push(r));
});

const declara = (regra: Rule, prop: string) => {
  let valor: string | undefined;
  regra.walkDecls(prop, (d) => void (valor = d.value));
  return valor;
};

/** As regras que trocam o `--cc-fg-3` fora dos blocos de tema: quem eleva o texto do escolhido. */
const elevam = () => regras.filter((r) => declara(r, '--cc-fg-3') && !r.selector.includes('data-theme'));

describe('o texto secundário sobre o fundo de escolhido', () => {
  it.each(Object.entries(TEMAS))('lê-se em toda superfície (%s)', (_nome, t) => {
    const solido = (token: string) => t.cor(token).slice(0, 3) as unknown as Rgb;
    const token = /^var\(--cc-([\w-]+)\)$/.exec(declara(elevam()[0] ?? postcss.rule(), '--cc-fg-3') ?? '')?.[1] ?? 'fg-3';
    const medidas = ['bg', 'painel', 'poco', 'vidro', 'pop'].map((fundo) => [
      fundo,
      contraste(solido(token), sobre(t.cor('iris-suave'), solido(fundo))),
    ]);
    expect(medidas.filter(([, razao]) => Number(razao) < PISO)).toEqual([]);
  });

  it('a regra alcança o fundo direto e o cartão marcado, e deixa o não marcado como está', () => {
    const seletores = elevam().flatMap((r) => r.selectors);
    expect(seletores).toContain('.bg-iris-suave');
    expect(seletores).toContain(".aria-checked\\:bg-iris-suave[aria-checked='true']");
    const [marcado, livre] = [...cartoes.matchAll(/<button[^>]*>/g)].map((m) => m[0]);
    expect(marcado).toMatch(/aria-checked="true"/);
    expect(livre).toMatch(/aria-checked="false"/);
    for (const botao of [marcado, livre]) {
      expect(botao).toContain('aria-checked:bg-iris-suave');
      expect(botao).not.toMatch(/["\s]bg-iris-suave/);
    }
  });
});

describe('a letra da tela dentro de um número', () => {
  it('o selo da origem mora num `.num` e fala a letra da tela', () => {
    expect(selo).toMatch(/class="num"><span class="[^"]*\bfont-sans\b/);
    expect(selo).toContain('da IA · conferida');
  });

  it('não herda o aperto da letra de máquina', () => {
    const aperto = regras.find((r) => r.selector === '.num');
    expect(aperto && declara(aperto, 'word-spacing'), 'o aperto do número continua').toBe('-0.2em');
    const solta = regras.find((r) => r.selector === '.num .font-sans');
    expect(solta && declara(solta, 'word-spacing')).toBe('normal');
    expect(solta && declara(solta, 'letter-spacing')).toBe('normal');
  });
});
