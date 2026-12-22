// Issue 565: a onda do Bruto era uma cor só, e o trecho que sai pintava por cima dela (1,7:1 contra o
// próprio fundo). Cada estado ganhou uma cor, e o fundo do trecho foi para trás da onda. Aqui se mede o que
// a tela compõe, nos três temas: a onda contra o fundo dela e um estado contra o outro, também para quem
// tem daltonismo. As porcentagens do tom e do véu saem do código que pinta, não de números copiados.
import { describe, expect, it } from 'vitest';
import { BORDA_DE_DENTRO } from '@/features/editor/fase1/contornoDeDentro';
import { FORCA_DO_TOCADO, TOKEN_DA_ONDA, type EstadoDaOnda } from '@/features/editor/fase1/ondaPorEstado';
import { VEU_DO_TRECHO } from '@/features/editor/fase1/origemDaBorda';
import { corDoSegmento } from '@/features/editor/fase1/trechoBadge';
import type { Desvio, DesvioCategoria } from '@/types/models';
import { croma, distancia, oklab, VISOES, type Visao } from './distanciaDeCor';
import { contraste, sobre, TEMAS, type Rgb, type Tema } from './pilhaSobreAurora';

const ESTADOS = Object.keys(TOKEN_DA_ONDA) as EstadoDaOnda[];
const DALTONISMOS = (Object.keys(VISOES) as Visao[]).filter((v) => v !== 'comum');
const CATEGORIAS: DesvioCategoria[] = ['imprecisao', 'repeticao', 'tangente', 'chat', 'silencio', 'disfluencia', 'enrolacao', 'tom', 'outro'];
const ORIGENS = ['claude', 'gemini', 'n8n', 'manual', 'tecnico'];

/** Todo tom que um trecho pode ter: por categoria e, sem ela, por origem. */
const TRECHOS = [
  ...CATEGORIAS.map((categoria) => ({ categoria, origem: 'claude' })),
  ...ORIGENS.map((origem) => ({ origem })),
] as unknown as Desvio[];

/** Lê `color-mix(in oklab, var(--cc-x) N%, transparent)`: o token com o alfa multiplicado. */
function lerMistura(t: Tema, css: string) {
  const m = /color-mix\(in oklab, var\(--cc-([\w-]+)\) (\d+)%, transparent\)/.exec(css);
  if (!m) throw new Error(`mistura que o teste não sabe ler: ${css}`);
  const [r, g, b, a] = t.cor(m[1]);
  return [r, g, b, (a * Number(m[2])) / 100] as [number, number, number, number];
}

const cor = (t: Tema, estado: EstadoDaOnda) => t.cor(TOKEN_DA_ONDA[estado].replace('--cc-', '')).slice(0, 3) as Rgb;
const semFaixa = (t: Tema) => t.cor('poco').slice(0, 3) as Rgb;
const doCorte = (t: Tema) => sobre(t.cor('iris-suave'), semFaixa(t));
const comTrecho = (t: Tema, desvio: Desvio, fundo: Rgb) =>
  sobre(lerMistura(t, VEU_DO_TRECHO), sobre(lerMistura(t, corDoSegmento(desvio)), fundo));

/** Os fundos dos trechos: cada tom sozinho e cada tom dentro de cada outro. */
function fundosDosTrechos(t: Tema): Rgb[] {
  const sozinhos = TRECHOS.map((d) => comTrecho(t, d, doCorte(t)));
  return [...sozinhos, ...sozinhos.flatMap((fora) => TRECHOS.map((d) => comTrecho(t, d, fora)))];
}
const fundosDe = (t: Tema, estado: EstadoDaOnda): Rgb[] =>
  estado === 'fora' ? [semFaixa(t)] : estado === 'fica' ? [doCorte(t)] : fundosDosTrechos(t);

const pares = ESTADOS.flatMap((a, i) => ESTADOS.slice(i + 1).map((b) => [a, b] as const));

/** No Cinza 18% a onda é toda escura, e "pela IA" fica perto de "por você" (`iaEVoce`): lá a pista é o friso. Já tocados, os três
 * escuros se igualam na onda, e quem os separa é só o fundo do trecho, cobrado no teste do fundo. */
type Piso = { comum: number; daltonico: number; fundo: number; tocado: number; soOFundoSeparaOTocado?: boolean; croma: number; iaEVoce?: { comum: number; daltonico: number } };
const PISOS: Record<string, Piso> = {
  escuro: { comum: 0.12, daltonico: 0.08, fundo: 0.075, tocado: 2, croma: 0.08 },
  claro: { comum: 0.115, daltonico: 0.085, fundo: 0.065, tocado: 1.9, croma: 0.08 },
  cinza: { comum: 0.14, daltonico: 0.14, fundo: 0.055, tocado: 1.85, croma: 0.06, iaEVoce: { comum: 0.07, daltonico: 0.06 }, soOFundoSeparaOTocado: true },
};

describe.each(Object.entries(PISOS))('a onda por estado: %s', (nome, piso) => {
  const t = TEMAS[nome as keyof typeof TEMAS];
  const pisoDoPar = (a: EstadoDaOnda, b: EstadoDaOnda) => (a === 'ia' && b === 'voce' && piso.iaEVoce) || piso;

  it.each(ESTADOS)('%s se vê a 3:1 em todo fundo que pode ter', (estado) => {
    for (const fundo of fundosDe(t, estado)) expect(contraste(cor(t, estado), fundo), `${fundo}`).toBeGreaterThanOrEqual(3);
  });

  // O que fica é o "aceso": a onda dele se solta do fundo mais que a do que sai, em qualquer trecho.
  it.each(['ia', 'voce'] as const)('o que fica chama mais que o que sai (%s)', (estado) => {
    const doQueFica = contraste(cor(t, 'fica'), doCorte(t));
    for (const fundo of fundosDosTrechos(t)) expect(contraste(cor(t, estado), fundo), `${fundo}`).toBeLessThanOrEqual(doQueFica);
  });

  it.each(pares)('%s e %s são cores distintas', (a, b) => {
    expect(distancia(cor(t, a), cor(t, b))).toBeGreaterThanOrEqual(pisoDoPar(a, b).comum);
  });

  it.each(pares)('%s e %s não se fundem para quem tem daltonismo', (a, b) => {
    for (const visao of DALTONISMOS) expect(distancia(cor(t, a), cor(t, b), visao), visao).toBeGreaterThanOrEqual(pisoDoPar(a, b).daltonico);
  });

  it('o fundo também separa: fora do corte, o que fica e o trecho que sai', () => {
    expect(distancia(semFaixa(t), doCorte(t))).toBeGreaterThanOrEqual(piso.fundo);
    for (const desvio of TRECHOS) {
      const fundo = comTrecho(t, desvio, doCorte(t));
      expect(distancia(fundo, doCorte(t)), corDoSegmento(desvio)).toBeGreaterThanOrEqual(0.07);
      expect(distancia(fundo, semFaixa(t)), corDoSegmento(desvio)).toBeGreaterThanOrEqual(0.13);
    }
  });

  // O já tocado é a mesma cor, mais fraca: abaixo de 3:1 por escolha, mas acima dos 1,1 a 1,9 de antes.
  it('o pedaço já tocado continua visível e se distingue do que falta tocar', () => {
    for (const estado of ESTADOS)
      for (const fundo of fundosDe(t, estado)) {
        const tocado = sobre([...cor(t, estado), FORCA_DO_TOCADO], fundo);
        expect(contraste(tocado, fundo), estado).toBeGreaterThanOrEqual(piso.tocado);
        expect(distancia(tocado, cor(t, estado)), estado).toBeGreaterThanOrEqual(0.09);
      }
  });

  it('já tocados, os quatro estados seguem distintos entre si', () => {
    const tocado = (estado: EstadoDaOnda, fundo: Rgb) => sobre([...cor(t, estado), FORCA_DO_TOCADO], fundo);
    for (const [a, b] of pares.filter(([, b]) => b === 'fora' || !piso.soOFundoSeparaOTocado)) {
      // Os dois trechos têm os mesmos fundos possíveis: comparam-se no mesmo, senão mediria o fundo.
      const mesmosFundos = a === 'ia' && b === 'voce';
      for (const fa of fundosDe(t, a))
        for (const fb of mesmosFundos ? [fa] : fundosDe(t, b))
          expect(distancia(tocado(a, fa), tocado(b, fb)), `${a}/${b}`).toBeGreaterThanOrEqual(0.06);
    }
  });

  it('o que sai pela IA e o que está fora são neutros; o ajustado por você tem cor, e não é a do destaque', () => {
    expect(croma(cor(t, 'ia'))).toBeLessThan(0.03);
    expect(croma(cor(t, 'fora'))).toBeLessThan(0.03);
    expect(croma(cor(t, 'voce'))).toBeGreaterThan(piso.croma);
    const [, a, b] = oklab(cor(t, 'voce'));
    const matiz = (Math.atan2(b, a) * 180) / Math.PI;
    expect(matiz).toBeGreaterThan(70);
    expect(matiz).toBeLessThan(115);
  });

  // O azul do trecho chegou a 0,023 da onda roxa em deuteranopia, na Névoa, e os dois se sobrepunham.
  it('sobre o trecho azul, a onda não é mais a roxa: é a cor que se solta do azul', () => {
    for (const voz of ['info', 'violeta'])
      for (const estado of ['ia', 'voce'] as const)
        for (const visao of Object.keys(VISOES) as Visao[])
          expect(distancia(cor(t, estado), t.cor(voz).slice(0, 3) as Rgb, visao), `${estado}/${voz} ${visao}`).toBeGreaterThanOrEqual(0.075);
  });

  it('o contorno do trecho dentro de outro se vê a 3:1 nos dois fundos', () => {
    const token = /^1px solid var\(--cc-([\w-]+)\)$/.exec(BORDA_DE_DENTRO)![1];
    for (const fundo of fundosDosTrechos(t)) expect(contraste(t.cor(token).slice(0, 3) as Rgb, fundo)).toBeGreaterThanOrEqual(3);
  });
});
