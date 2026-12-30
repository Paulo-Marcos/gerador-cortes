import { execFileSync } from 'node:child_process';
import { describe, expect, it } from 'vitest';
import { ZOOM_MAXIMO, ZOOM_MINIMO, ampliar, centrarEm, foiSalto, medirEixo } from '../eixoDaOnda';

const comRolador = (rolador: object | null) =>
  ({ firstElementChild: { shadowRoot: { querySelector: () => rolador } } }) as unknown as HTMLElement;
const onda = (duracao: number) => ({ getDuration: () => duracao });

describe('o vídeo saltou ou só tocou', () => {
  it('a 2,5×, a tela presa por 0,35 s não vira salto', () => {
    expect(foiSalto(0.35 * 2.5, 0.35)).toBe(false);
  });
  it('na velocidade máxima, meio segundo sem desenhar também não', () => {
    expect(foiSalto(0.5 * 4, 0.5)).toBe(false);
  });
  it.each([5, -5, 1])('ir %s s de um quadro para o outro é salto', (andou) => {
    expect(foiSalto(andou, 0.016)).toBe(true);
  });
  it('voltar um tiquinho não é salto', () => {
    expect(foiSalto(-0.3, 0.016)).toBe(false);
  });
});

describe('a escala é a da tela', () => {
  it('sai da largura desenhada, e não de 50 × zoom', () => {
    expect(medirEixo(comRolador({ scrollWidth: 20_398 }), onda(409.245))?.pxPorSegundo).toBeCloseTo(49.84, 2);
  });
  it('sem onda, sem duração ou sem largura não há escala', () => {
    expect(medirEixo(null, onda(10))).toBeNull();
    expect(medirEixo(comRolador({ scrollWidth: 100 }), null)).toBeNull();
    expect(medirEixo(comRolador({ scrollWidth: 100 }), onda(0))).toBeNull();
    expect(medirEixo(comRolador({ scrollWidth: 0 }), onda(10))).toBeNull();
  });
  it('centrar põe o instante no meio da vista, sem passar do começo', () => {
    const rolador = { scrollLeft: 0, clientWidth: 800 } as HTMLElement;
    centrarEm({ rolador, pxPorSegundo: 50 }, 100);
    expect(rolador.scrollLeft).toBe(4600);
    centrarEm({ rolador, pxPorSegundo: 50 }, 2);
    expect(rolador.scrollLeft).toBe(0);
  });
  it('o zoom para nos limites', () => {
    expect(ampliar(19, 1.5)).toBe(ZOOM_MAXIMO);
    expect(ampliar(0.11, 1 / 1.5)).toBe(ZOOM_MINIMO);
  });
});

it('só o motor comum cria onda: nenhuma tela tem o próprio', () => {
  const arquivos = execFileSync('git', ['grep', '-l', '-F', '--untracked', 'WaveSurfer.create(', '--', 'src/*.ts', 'src/*.tsx'], {
    encoding: 'utf8',
    timeout: 60_000,
  });
  const doApp = arquivos.trim().split('\n').filter((arquivo) => !arquivo.includes('__tests__'));
  expect(doApp).toEqual(['src/shared/onda/criarOnda.ts']);
});
