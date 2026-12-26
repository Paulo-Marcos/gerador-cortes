import type { ComponentProps } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { PartesDaSincronia } from '../PartesDaSincronia';
import {
  dizerAtrasoDaWebcam,
  partesDaWebcam,
  webcamSemResposta,
  type ParteDaSincronia,
  type SincroniaMedida,
} from '../regrasDaParte';

// RN-56: a live com a webcam atrasada do começo ao fim: a tela diz quanto e o operador responde.

type Props = ComponentProps<typeof PartesDaSincronia>;
const CAIXA = { x: 0, y: 0, w: 1, h: 1 };
const MEDIDA: SincroniaMedida = {
  medida: 'medida',
  caixas: { webcam: CAIXA, tela: CAIXA },
  automaticas: [],
  webcam_atrasada: [{ inicio_seg: 0, fim_seg: 100, atraso_ms: 700, ja_corrige_ms: 0 }],
};
const parte = (inicio_seg: number, fim_seg: number, atraso_ms: number): ParteDaSincronia => ({
  inicio_seg, fim_seg, atraso_ms, alvo: 'webcam',
});

const desenhar = (props: Partial<Props> = {}) =>
  renderToStaticMarkup(
    <PartesDaSincronia
      corte={{ inicio_seg: 0, fim_seg: 100 }} lista={[]} mudar={vi.fn()} falhou={false} currentTime={5}
      tocarDe={vi.fn()} ajusteInteiroMs={0} medida={MEDIDA} {...props}
    />,
  );
const AVISO = 'A webcam parece fora da voz na live inteira';

// O clique nos botões é provado no navegador: `backend/e2e/test_webcam_atrasada.py`.
describe('o aviso da webcam atrasada na live inteira', () => {
  it('diz quanto, e não diz ao lado que a medida nada achou', () => {
    const html = desenhar();
    expect(html).toContain(AVISO);
    expect(html).toContain('00:00:00 → 00:01:40</span> cerca de 0,7 s atrasada');
    expect(html).not.toContain('não achou parte fora');
  });

  it('some quando o operador ajusta, dispensa ou mexe no corte inteiro', () => {
    expect(desenhar({ lista: [parte(0, 100, 650)] })).not.toContain(AVISO);
    const dispensado = desenhar({ lista: [parte(0, 100, 0)] });
    expect(dispensado).not.toContain(AVISO);
    expect(dispensado).toContain('como está na live');
    expect(desenhar({ ajusteInteiroMs: -650 })).not.toContain(AVISO);
  });

  it('sem live atrasada, nada muda na tela', () => {
    const html = desenhar({ medida: { ...MEDIDA, webcam_atrasada: [] } });
    expect(html).not.toContain(AVISO);
    expect(html).toContain('não achou parte fora');
  });

  it('não oferece mais partes do que o corte aceita', () => {
    const lista = Array.from({ length: 20 }, (_, i) => parte(i, i + 1, 10));
    expect(desenhar({ lista })).toMatch(/<button[^>]*disabled=""[^>]*>Ajustar a webcam</);
    expect(desenhar()).not.toMatch(/<button[^>]*disabled=""[^>]*>Ajustar a webcam</);
  });
});

describe('o que falta responder', () => {
  it('é só o que as partes à mão não cobrem', () => {
    expect(webcamSemResposta(MEDIDA, [parte(20, 30, 500)], 0).map((a) => [a.inicio_seg, a.fim_seg])).toEqual([[0, 20], [30, 100]]);
    expect(webcamSemResposta(undefined, [], 0)).toEqual([]);
  });

  it('soma o atraso geral ao degrau que o bruto já corrige, e deixar mantém o degrau', () => {
    const pedaco = (inicio_seg: number, fim_seg: number, ja_corrige_ms: number) => ({ inicio_seg, fim_seg, atraso_ms: 700, ja_corrige_ms });
    const medida = { webcam_atrasada: [pedaco(0, 40, 0), pedaco(40, 60, 300), pedaco(60, 100, 0)] };
    const atrasadas = webcamSemResposta(medida, [], 0);
    expect(partesDaWebcam(atrasadas, true)).toEqual([parte(0, 40, 700), parte(40, 60, 1000), parte(60, 100, 700)]);
    expect(partesDaWebcam(atrasadas, false)).toEqual([parte(0, 40, 0), parte(40, 60, 300), parte(60, 100, 0)]);
  });

  it('diz o sentido e arredonda ao décimo', () => {
    expect(dizerAtrasoDaWebcam(733)).toBe('cerca de 0,7 s atrasada');
    expect(dizerAtrasoDaWebcam(-267)).toBe('cerca de 0,3 s adiantada');
  });
});
