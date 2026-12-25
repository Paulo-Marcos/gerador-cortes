import type { ComponentProps } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { TooltipProvider } from '@/components/ui/tooltip';
import { listarPendencias } from '../../PendenciasDoCorte';
import { descreverOBruto } from '../descreverOBruto';
import { PartesDaSincronia } from '../PartesDaSincronia';
import { PerguntaDoSom } from '../PerguntaDoSom';
import type { SincroniaMedida } from '../regrasDaParte';

type Props = ComponentProps<typeof PartesDaSincronia>;
const CAIXA = { x: 0, y: 0, w: 1, h: 1 };
const MEDIDA: SincroniaMedida = {
  medida: 'medida',
  caixas: { webcam: CAIXA, tela: CAIXA },
  automaticas: [
    { camada: 'webcam', inicio_seg: 40, fim_seg: 50, atraso_ms: 600, trechos: [{ inicio_seg: 40, fim_seg: 50 }], no_bruto: true },
    { camada: 'tela', inicio_seg: 60, fim_seg: 70, atraso_ms: -300, trechos: [], no_bruto: false },
  ],
};
const BASE: Props = {
  corte: { inicio_seg: 0, fim_seg: 100 },
  lista: [],
  mudar: vi.fn(),
  falhou: false,
  currentTime: 5,
  tocarDe: vi.fn(),
  ajusteInteiroMs: 0,
};
const desenhar = (props: Partial<Props> = {}) => renderToStaticMarkup(<PartesDaSincronia {...BASE} {...props} />);

describe('RN-64: as partes na pergunta do som', () => {
  it('lista cada parte com o tempo da live, o alvo e o valor, e deixa mudar e remover', () => {
    const html = desenhar({
      lista: [
        { inicio_seg: 10, fim_seg: 20, atraso_ms: 700, alvo: 'webcam' },
        { inicio_seg: 30, fim_seg: 35, atraso_ms: 0, alvo: 'webcam' },
      ],
    });
    expect(html).toContain('00:00:10 → 00:00:20');
    expect(html).toContain('webcam +700\u00a0ms');
    expect(html).toContain('como está na live');
    expect(html).toContain('aria-label="Tocar a parte de 00:00:10 com o ajuste"');
    expect(html).toContain('aria-label="Mudar a parte de 00:00:10"');
    expect(html).toContain('aria-label="Remover a parte de 00:00:30"');
  });

  it('mostra o que a medida achou, se o bruto corrige, e o gesto de cada caso', () => {
    const html = desenhar({ medida: MEDIDA });
    expect(html).toContain('webcam +600 ms');
    expect(html).toContain('O bruto já corrige.');
    expect(html).toContain('aria-label="Desligar: parte automática de 00:00:40"');
    expect(html).not.toContain('aria-label="Aceitar: parte automática de 00:00:40"');
    expect(html).toContain('aria-label="Aceitar: parte automática de 00:01:00"');
    expect(html).not.toContain('aria-label="Desligar: parte automática de 00:01:00"');
  });

  it('diz quando não há o que mostrar, e por quê', () => {
    const sem = (medida: SincroniaMedida['medida']) => desenhar({ medida: { ...MEDIDA, medida, automaticas: [] } });
    expect(sem('sem_medida')).toContain('ainda não foi medida');
    expect(sem('sem_sinal')).toContain('não conseguiu comparar');
    expect(sem('medida')).toContain('não achou parte fora');
    expect(desenhar({ falhou: true })).toContain('Não foi possível ler');
  });

  it('com vinte partes, não oferece mais uma', () => {
    const lista = Array.from({ length: 20 }, (_, i) => ({ inicio_seg: 10 + i, fim_seg: 11 + i, atraso_ms: 10, alvo: 'webcam' as const }));
    expect(desenhar({ lista })).toMatch(/<button[^>]*disabled=""[^>]*title="Um corte aceita até 20 partes\."/);
  });

  it('a pergunta 3 traz as partes abaixo do ajuste do corte inteiro', () => {
    const som = {
      offsetMs: 0, mudarOffset: vi.fn(), podeOuvir: true, ouvindo: false, estadoDoPreview: 'desligado' as const,
      alternarOuvir: vi.fn(), pararDeOuvir: vi.fn(), certo: false, marcarCerto: vi.fn(), partes: BASE,
    };
    const html = renderToStaticMarkup(<TooltipProvider><PerguntaDoSom som={som} /></TooltipProvider>);
    expect(html.indexOf('Só uma parte está fora?')).toBeGreaterThan(html.indexOf('Está certo'));
  });

  it('a faixa do bruto conta as partes, e a pendência diz que foi a sincronia', () => {
    const corte = { inicio_seg: 0, fim_seg: 60 };
    expect(descreverOBruto(corte, 0).sincronia).toBe('sincronia do áudio 0 ms');
    expect(descreverOBruto({ ...corte, sincronia_por_parte: [1, 2] }, 40).sincronia).toBe('sincronia do áudio +40 ms e 2 partes ajustadas');
    const limpo = { brutoDefasado: true, alertasAbertos: 0, avisosDeCena: 0, totalDeCenas: 0, cenasValidadas: true };
    expect(listarPendencias({ ...limpo, sincroniaMudou: true })).toEqual(['a sincronia mudou depois do bruto']);
  });
});
