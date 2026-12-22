import { afterEach, describe, expect, it, vi } from 'vitest';
import { contornosDeDentro } from '../contornoDeDentro';
import { faixasDaOnda, pintarFaixas, type EstadoDaOnda, type RegiaoDaOnda } from '../ondaPorEstado';

// A onda do Bruto na cor do estado de cada pedaço: que faixas saem das regiões desenhadas, e onde
// cada uma cai no canvas (que é um pedaço da onda, com a densidade de pixels da tela).

const regiao = (id: string, start: number, end: number, trecho?: string): RegiaoDaOnda => ({
  id,
  start,
  end,
  element: { getAttribute: (nome: string) => (nome === 'data-trecho' ? (trecho ?? null) : null) },
});

const CORES: Record<EstadoDaOnda, string> = { fica: 'FICA', ia: 'IA', voce: 'VOCE', fora: 'FORA' };

/** Um canvas que guarda a cor de cada pixel da largura. */
function canvasFalso({ esquerda, largura, densidade = 1 }: { esquerda: number; largura: number; densidade?: number }) {
  const pixels: string[] = Array(largura * densidade).fill('ORIGINAL');
  const operacoes: string[] = [];
  const ctx = {
    fillStyle: '',
    globalCompositeOperation: 'source-over',
    fillRect(x: number, y: number, w: number, h: number) {
      expect([y, h]).toEqual([0, 40]);
      operacoes.push(this.globalCompositeOperation);
      for (let i = Math.round(x); i < Math.round(x + w); i++) pixels[i] = this.fillStyle;
    },
  };
  const canvas = { width: largura * densidade, height: 40, style: { left: `${esquerda}px`, width: `${largura}px` }, getContext: () => ctx };
  return { canvas: canvas as unknown as HTMLCanvasElement, pixels, operacoes, ctx };
}

afterEach(() => void vi.unstubAllGlobals());

describe('faixasDaOnda', () => {
  it('fora por baixo de tudo, depois o corte e, por cima, cada trecho pela sua origem', () => {
    const faixas = faixasDaOnda(
      [regiao('corte-principal', 20, 80), regiao('desvio-0', 30, 40, 'ia'), regiao('desvio-1', 50, 55, 'voce'), regiao('alerta-x', 60, 62)],
      100,
    );
    expect(faixas).toEqual([
      { estado: 'fora', inicio: 0, fim: 100 },
      { estado: 'fica', inicio: 20, fim: 80 },
      { estado: 'ia', inicio: 30, fim: 40 },
      { estado: 'voce', inicio: 50, fim: 55 },
    ]);
  });

  it('o trecho dentro de outro não troca a cor: a onda segue na do que o contém', () => {
    const faixas = faixasDaOnda([regiao('desvio-0', 30, 40, 'voce'), regiao('desvio-1', 32, 35, 'dentro')], 100);
    expect(faixas.map((f) => f.estado)).toEqual(['fora', 'voce']);
  });
});

describe('pintarFaixas', () => {
  const faixas = faixasDaOnda([regiao('corte-principal', 2, 8), regiao('desvio-0', 4, 6, 'ia')], 10);

  it('cada segundo do canvas sai na cor do seu estado, só onde há barra', () => {
    const { canvas, pixels, operacoes, ctx } = canvasFalso({ esquerda: 0, largura: 10 });
    pintarFaixas(canvas, faixas, 1, CORES);
    expect(pixels).toEqual(['FORA', 'FORA', 'FICA', 'FICA', 'IA', 'IA', 'FICA', 'FICA', 'FORA', 'FORA']);
    expect(new Set(operacoes)).toEqual(new Set(['source-atop']));
    expect(ctx.globalCompositeOperation).toBe('source-over');
  });

  it('num canvas do meio da onda, em tela densa, a faixa cai no lugar certo', () => {
    const { canvas, pixels } = canvasFalso({ esquerda: 5, largura: 5, densidade: 2 });
    pintarFaixas(canvas, faixas, 1, CORES);
    expect(pixels).toEqual(['IA', 'IA', 'FICA', 'FICA', 'FICA', 'FICA', 'FORA', 'FORA', 'FORA', 'FORA']);
  });

  it('sem a cor do estado (token ausente), a barra fica como nasceu', () => {
    const { canvas, pixels } = canvasFalso({ esquerda: 0, largura: 10 });
    pintarFaixas(canvas, faixas, 1, { ...CORES, ia: '', fora: '', fica: '' });
    expect(new Set(pixels)).toEqual(new Set(['ORIGINAL']));
  });
});

describe('contornosDeDentro', () => {
  it('um contorno por trecho dentro de outro, no eixo da onda e na altura da faixa', () => {
    const estilos = contornosDeDentro([regiao('desvio-0', 10, 40, 'ia'), regiao('desvio-1', 20, 25, 'dentro')], 50);
    expect(estilos).toHaveLength(1);
    expect(estilos[0]).toContain('left:40%;width:10%');
    expect(estilos[0]).toContain('top:calc(30% - 1px);height:calc(40% + 2px)');
    expect(estilos[0]).toContain('border:1px solid var(--cc-onda-sai)');
  });
});
