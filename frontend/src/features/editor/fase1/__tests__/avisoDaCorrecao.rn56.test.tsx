import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import type { Corte } from '@/types/models';
import { AvisoDaWebcam } from '../AvisoDaWebcam';
import { usePartesDaSincronia } from '../usePartesDaSincronia';
import { doProximoBruto, pedacosDaPrevia, type SincroniaMedida } from '../regrasDaParte';

// RN-56: antes de aprovar, a tela diz o que o app vai corrigir sozinho; responder é opcional.

const CAIXA = { x: 0, y: 0, w: 1, h: 1 };
const medida = (atraso_ms: number, muda: Partial<SincroniaMedida> = {}): SincroniaMedida => ({
  medida: 'medida',
  caixas: { webcam: CAIXA, tela: CAIXA },
  automaticas: [],
  webcam_atrasada: [{ inicio_seg: 0, fim_seg: 100, atraso_ms, ja_corrige_ms: 0 }],
  proximo_bruto: [],
  bruto_corrigido: false,
  ...muda,
});
const corrige = (atraso_ms: number) => ({ proximo_bruto: [{ inicio_seg: 0, fim_seg: 100, atraso_ms }] });
const desenhar = (m: SincroniaMedida, temBruto = false) =>
  renderToStaticMarkup(
    <AvisoDaWebcam medida={m} partes={[]} ajusteInteiroMs={0} temBruto={temBruto} onAcrescentar={vi.fn()} />,
  );

describe('o aviso diz o que o app faz se ninguém responder', () => {
  it('corrige ao aprovar, e dá para ajustar antes', () => {
    const html = desenhar(medida(700, corrige(700)));
    expect(html).toContain('A webcam parece cerca de 0,7 s depois da voz');
    expect(html).toContain('Ao aprovar, o app corrige.');
    expect(html).toContain('>Ajustar antes<');
    expect(html).toContain('>Deixar como está<');
    expect(desenhar(medida(-400, corrige(-400)))).toContain('cerca de 0,4 s antes da voz');
  });

  it('com o bruto pronto, corrige ao refazer; corrigido, não promete de novo', () => {
    expect(desenhar(medida(700, corrige(700)), true)).toContain('Ao refazer o bruto, o app corrige.');
    const pronto = desenhar(medida(700, { ...corrige(700), bruto_corrigido: true }), true);
    expect(pronto).toContain('O bruto já saiu com a webcam corrigida em cerca de 0,7 s');
    expect(pronto).not.toContain('o app corrige.');
  });

  it('pouco atraso: diz que pode ser erro da medida e que não corrige', () => {
    const html = desenhar(medida(233));
    expect(html).toContain('Parece só cerca de 0,2 s fora, e parte pode ser erro da medida. O app não corrige sozinho.');
    expect(html).toContain('>Ajustar a webcam<');
  });

  it('o degrau corrigido não faz o app prometer a live inteira', () => {
    // O bruto tira só os 300 ms do degrau; os 233 da live inteira ficam.
    const html = desenhar(medida(233, corrige(300)));
    expect(html).toContain('O app não corrige sozinho.');
  });

  it('no vídeo montado, que a emenda não corrige, segue o aviso de antes', () => {
    expect(desenhar(medida(700))).toContain('A webcam parece fora da voz na live inteira');
  });
});

describe('a prévia mostra o que o próximo bruto traz', () => {
  it('com a live inteira e o degrau, e a parte à mão por cima', () => {
    const m = medida(700, {
      proximo_bruto: [
        { inicio_seg: 0, fim_seg: 40, atraso_ms: 700 },
        { inicio_seg: 40, fim_seg: 100, atraso_ms: 1000 },
      ],
    });
    const parte = { inicio_seg: 30, fim_seg: 50, atraso_ms: 650, alvo: 'webcam' as const };
    const pedacos = pedacosDaPrevia([parte], doProximoBruto(m), 0);
    expect(pedacos.map((p) => [p.inicio_seg, p.fim_seg, p.atrasoMs])).toEqual([[0, 30, 700], [30, 50, 650], [50, 100, 1000]]);
    expect(doProximoBruto(undefined)).toEqual([]);
  });

  it('e é essa a correção que chega ao player', () => {
    const client = new QueryClient();
    client.setQueryData(['sincronia-por-parte', 'c1', 0, undefined], medida(700, corrige(700)));
    let naPrevia: unknown;
    function Player() {
      const corte = { id: 'c1', inicio_seg: 0, fim_seg: 100 } as Corte;
      naPrevia = usePartesDaSincronia({ corte, ajusteInteiroMs: 0, currentTime: 0, onMudar: vi.fn(), onTocarDe: vi.fn() }).naPrevia;
      return null;
    }
    renderToStaticMarkup(
      <QueryClientProvider client={client}>
        <Player />
      </QueryClientProvider>,
    );
    expect(naPrevia).toMatchObject({ pedacos: [{ inicio_seg: 0, fim_seg: 100, atrasoMs: 700 }] });
  });
});
