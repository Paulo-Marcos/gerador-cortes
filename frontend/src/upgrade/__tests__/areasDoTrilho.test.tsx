// ADR-0022: o menu lateral ganhou cor. Cada bloco tem a sua (Produção azul, Inteligência roxo,
// Ferramentas verde), só no ladrilho do ícone. A Fila fica de fora: o disco dela é estado. O item atual continua sendo o do ladrilho neutro cheio,
// e a cor do bloco não pode passar pela do destaque nem pela de um estado (ADR-0019, ADR-0020).
import { readdirSync, readFileSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';
import postcss from 'postcss';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import tailwindcss from 'tailwindcss';
import { describe, expect, it, vi } from 'vitest';
import { distancia, oklab } from '@/styles/__tests__/distanciaDeCor';
import { contraste, sobre, TEMAS, type Rgb } from '@/styles/__tests__/pilhaSobreAurora';
import config from '../../../tailwind.config';
import { GlobalRail, type GlobalRailProps } from '../GlobalRail';
import { menuDoTrilho, type Grupo } from '../upgradeRoutes';

const AREAS: Grupo[] = ['producao', 'inteligencia', 'ferramentas'];
const FILA = { titulo: '2 na fila', sub: 'Final · 64%', progresso: 64, onAbrir: vi.fn() };
const menu = menuDoTrilho();

const trilho = (p: Partial<GlobalRailProps> = {}, rota = '/') =>
  renderToStaticMarkup(
    <MemoryRouter initialEntries={[rota]}>
      <GlobalRail expandido onAlternar={vi.fn()} telaAtual="biblioteca" menu={menu} fila={FILA} {...p} />
    </MemoryRouter>,
  );

/** Cada item do menu: o nome, a área pintada no ladrilho (se houver), a força do fundo e se é o atual. */
function itens(html: string) {
  const nav = html.slice(html.indexOf('<nav'));
  return [...nav.matchAll(/<(a|button) ([^>]*)>(.*?)<\/\1>/g)].map(([, , atributos, dentro]) => {
    const cor = /bg-area-(\w+)\/(\d+) text-area-(\w+)/.exec(dentro);
    return {
      nome: /title="([^"·]+)/.exec(atributos)![1].trim(),
      area: cor?.[1],
      glifo: cor?.[3],
      forca: Number(cor?.[2]) / 100,
      atual: atributos.includes('aria-current="page"'),
      discoEmNeutro: /bg-vidro-3(?:(?!<\/span>).)*conic-gradient\(var\(--cc-info\)/.test(dentro),
      neutroCheio: dentro.includes('bg-iris text-sobre-iris'),
    };
  });
}

describe.each([true, false])('a cor de cada bloco (expandido: %s)', (expandido) => {
  it('todo item leva a cor do seu bloco; a Fila, que mostra estado, fica no ladrilho neutro', () => {
    const vistos = itens(trilho({ expandido, telaAtual: 'erro' }));
    const esperado = [
      ...menu.producao.map((i) => [i.texto, 'producao']),
      [FILA.titulo, undefined],
      ...menu.inteligencia.map((i) => [i.texto, 'inteligencia']),
      ...menu.ferramentas.map((i) => [i.texto, 'ferramentas']),
    ];
    expect(vistos.map((i) => [i.nome, i.area])).toEqual(esperado);
    for (const i of vistos) expect(i.glifo, i.nome).toBe(i.area);
    expect(vistos.filter((i) => i.discoEmNeutro).map((i) => i.nome)).toEqual([FILA.titulo]);
  });

  it.each(AREAS.flatMap((a) => menu[a]).map((i) => [i.id, i.texto, i.to] as const))(
    'em %s, só o item atual fica no neutro cheio, sem a cor do bloco',
    (telaAtual, texto, rota) => {
      const vistos = itens(trilho({ expandido, telaAtual }, rota));
      const [atual, ...outros] = vistos.filter((i) => i.atual);
      expect(outros).toEqual([]);
      expect(atual).toMatchObject({ nome: texto, area: undefined, neutroCheio: true });
      for (const i of vistos.filter((v) => !v.atual)) {
        expect(i.neutroCheio, i.nome).toBe(false);
        expect(Boolean(i.area) || i.discoEmNeutro, i.nome).toBe(true);
      }
    },
  );
});

it('na tela da Fila, é ela que fica no neutro cheio', () => {
  const fila = itens(trilho({ telaAtual: 'fila', filaAtiva: true })).filter((i) => i.atual);
  expect(fila).toEqual([expect.objectContaining({ nome: FILA.titulo, area: undefined, neutroCheio: true })]);
});

it('o Tailwind gera a regra de cada cor (classe sem CSS some em silêncio)', async () => {
  const html = trilho({ telaAtual: 'erro' });
  const { css } = await postcss([tailwindcss({ ...config, content: [{ raw: html, extension: 'html' }] })]).process('@tailwind utilities;', { from: undefined });
  for (const a of AREAS) for (const uso of [`.bg-area-${a}\\/20`, `.text-area-${a}`]) expect(css).toContain(uso);
});

/** Distância mínima (OKLab) até o destaque, os estados e o neutro. O par mais justo é o roxo da Ardósia. */
const LONGE_DA_VOZ = { escuro: 0.06, claro: 0.09, cinza: 0.1 };
const ENTRE_AREAS = 0.15;

describe.each(Object.entries(LONGE_DA_VOZ))('no tema %s', (nome, longeDaVoz) => {
  const t = TEMAS[nome as keyof typeof TEMAS];
  const cor = (token: string) => t.cor(token).slice(0, 3) as Rgb;
  const forca = itens(trilho({ telaAtual: 'erro' }))[0].forca;
  const ladrilho = (a: Grupo, fundo: string) => sobre([...cor(`area-${a}`), forca], cor(fundo));
  // O trilho é painel; o item sob o ponteiro, vidro-2.
  const FUNDOS = ['painel', 'vidro-2'];

  it('o ícone se vê a 3:1 no próprio ladrilho (WCAG 1.4.11), em repouso e sob o ponteiro', () => {
    for (const a of AREAS) for (const f of FUNDOS)
      expect(contraste(cor(`area-${a}`), ladrilho(a, f)), `${a}/${f}`).toBeGreaterThanOrEqual(3);
  });

  it('o rótulo do item se lê a 4,5:1', () => {
    expect(contraste(cor('fg-2'), cor('painel')), 'repouso').toBeGreaterThanOrEqual(4.5);
    for (const [texto, f] of [['fg', 'vidro-2'], ['sobre-iris', 'iris']]) expect(contraste(cor(texto), cor(f)), texto).toBeGreaterThanOrEqual(4.5);
  });

  it('o ladrilho do atual se solta por luz, a 3:1, do próprio item e do ladrilho de qualquer bloco', () => {
    expect(contraste(cor('iris'), cor('vidro-2')), 'o próprio item').toBeGreaterThanOrEqual(3);
    for (const a of AREAS) expect(contraste(cor('iris'), ladrilho(a, 'painel')), a).toBeGreaterThanOrEqual(3);
  });

  it('o progresso da Fila se vê a 3:1 sobre o ladrilho neutro dela', () => {
    expect(contraste(cor('info'), cor('vidro-3'))).toBeGreaterThanOrEqual(3);
  });

  it('a cor do bloco não passa pelo destaque nem por um estado', () => {
    for (const a of AREAS) for (const voz of ['aviso', 'info', 'ok', 'erro', 'fire', 'iris'])
      expect(distancia(cor(`area-${a}`), cor(voz)), `${a}/${voz}`).toBeGreaterThanOrEqual(longeDaVoz);
  });

  // Azul e roxo se fundem no daltonismo: a cor do bloco só repete o que o título e a ordem já dizem.
  it('os três blocos se distinguem entre si', () => {
    for (const [a, b] of [['producao', 'inteligencia'], ['producao', 'ferramentas'], ['inteligencia', 'ferramentas']])
      expect(distancia(cor(`area-${a}`), cor(`area-${b}`)), `${a}/${b}`).toBeGreaterThanOrEqual(ENTRE_AREAS);
  });

  it('Produção é azul, Inteligência é roxo e Ferramentas é verde, com força', () => {
    const faixas = { producao: [240, 270], inteligencia: [295, 320], ferramentas: [135, 160] };
    for (const [a, [de, ate]] of Object.entries(faixas)) {
      const [, x, y] = oklab(cor(`area-${a}`));
      const matiz = ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
      expect(matiz, a).toBeGreaterThan(de);
      expect(matiz, a).toBeLessThan(ate);
      expect(Math.hypot(x, y), a).toBeGreaterThanOrEqual(0.12);
    }
  });
});

it('a cor de bloco só mora no trilho', () => {
  const src = resolve(__dirname, '../..');
  const usam = (readdirSync(src, { recursive: true }) as string[])
    .filter((f) => /\.(tsx?|css)$/.test(f) && !/__tests__/.test(f))
    .filter((f) => /\barea-(producao|inteligencia|ferramentas)\b/.test(readFileSync(join(src, f), 'utf8')))
    .map((f) => relative('.', f).replace(/\\/g, '/'));
  expect(usam.sort()).toEqual(['styles/tokens.css', 'upgrade/GlobalRail.tsx']);
});
