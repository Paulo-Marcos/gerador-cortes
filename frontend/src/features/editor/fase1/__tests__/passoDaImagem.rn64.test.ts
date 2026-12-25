import { describe, expect, it } from 'vitest';
import { momentoDaParte, passoDoSegundoVideo, recorteDoAlvo } from '../passoDaImagem';

const PEDACO = { inicio_seg: 10, fim_seg: 20, atrasoMs: 700, alvo: 'webcam' as const };
const segundo = (t: number, mais = {}) => ({ t, buscando: false, duracao: 1000, demoraDoPulo: 0.2, ...mais });
const tocando = (t: number, velocidade = 1) => ({ t, parado: false, velocidade });
const parado = (t: number) => ({ t, parado: true, velocidade: 1 });
const DENTRO = { pedaco: PEDACO, dentro: true };

describe('RN-64: o segundo vídeo da prévia', () => {
  it('entra na borda do início e sai na do fim, e se prepara pouco antes', () => {
    expect(momentoDaParte([PEDACO], 5)).toBeNull();
    expect(momentoDaParte([PEDACO], 7)?.dentro).toBe(false);
    expect(momentoDaParte([PEDACO], 10)?.dentro).toBe(true);
    expect(momentoDaParte([PEDACO], 20)).toBeNull();
  });
  it('antes da parte espera escondido no quadro em que ela começa', () => {
    const antes = { pedaco: PEDACO, dentro: false };
    expect(passoDoSegundoVideo(antes, tocando(8), segundo(0))).toMatchObject({ mostrar: false, tocar: false, irPara: 10.7 });
    expect(passoDoSegundoVideo(antes, tocando(8), segundo(10.7))).toEqual({ mostrar: false, tocar: false });
  });
  it('parado, só mostra depois de chegar no quadro certo', () => {
    expect(passoDoSegundoVideo(DENTRO, parado(12), segundo(12))).toMatchObject({ mostrar: false, irPara: 12.7 });
    expect(passoDoSegundoVideo(DENTRO, parado(12), segundo(12.7))).toEqual({ mostrar: true, tocar: false });
    expect(passoDoSegundoVideo(DENTRO, parado(12), segundo(12.7, { buscando: true })).mostrar).toBe(false);
  });
  it('tocando, acerta o passo sem pular; longe, pula mirando onde o vídeo vai estar', () => {
    const adiantado = passoDoSegundoVideo(DENTRO, tocando(12), segundo(12.75));
    expect(adiantado.mostrar).toBe(true);
    expect(adiantado.velocidade).toBeLessThan(1);
    expect(passoDoSegundoVideo(DENTRO, tocando(12), segundo(12.4))).toMatchObject({ mostrar: false, velocidade: 1.5 });
    expect(passoDoSegundoVideo(DENTRO, tocando(12, 2), segundo(3)).irPara).toBeCloseTo(13.1);
  });
  it('sem fonte vale a imagem original, como no bruto', () => {
    const noZero = { pedaco: { ...PEDACO, inicio_seg: 0, atrasoMs: -700 }, dentro: true };
    expect(passoDoSegundoVideo(noZero, tocando(0.5), segundo(0)).mostrar).toBe(false);
    expect(passoDoSegundoVideo(DENTRO, tocando(12), segundo(12, { duracao: 12.5 })).mostrar).toBe(false);
  });
  it('recorta só o alvo, e abre lugar para a barra do player', () => {
    const caixas = { webcam: { x: 0.75, y: 0.5, w: 0.25, h: 0.25 }, tela: { x: 0, y: 0, w: 0.75, h: 1 } };
    expect(recorteDoAlvo('webcam', caixas)).toBe('inset(50% 0% max(25%, var(--controles, 0px)) 75%)');
    expect(recorteDoAlvo('imagem')).toBe('inset(0% 0% max(0%, var(--controles, 0px)) 0%)');
    expect(recorteDoAlvo('webcam')).toBe('inset(100%)');
  });
});
