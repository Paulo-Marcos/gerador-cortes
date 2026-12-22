import { readFileSync } from 'node:fs';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { SugestoesDasIas } from '@/features/porque-do-corte/SugestoesDasIas';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import type { Corte } from '@/types/models';
import config from '../../../../tailwind.config';
import { CorteLinhaAp } from '../CorteLinhaAp';

// RN-53 (#568): a sugestão de cada IA é a informação secundária da linha, então o horário
// dela não pode sair maior que o do corte. O `.num` fixa o próprio tamanho e ignora o do
// contêiner; só uma classe `text-*` no mesmo elemento o vence.

const ESCALA = config.theme?.extend?.fontSize as Record<string, [string, unknown]>;
const TAMANHO_DO_NUM = /\.num\s*\{[^}]*font-size:\s*(\d+)px/.exec(readFileSync('src/index.css', 'utf8'))?.[1];

/** O tamanho, em px, que o navegador dá a um elemento com estas classes. */
function tamanhoEmPx(classes: string): number {
  const degrau = classes.split(/\s+/).find((c) => c.startsWith('text-') && c.slice(5) in ESCALA);
  return degrau ? parseInt(ESCALA[degrau.slice(5)][0], 10) : Number(TAMANHO_DO_NUM);
}

/** Cada intervalo desenhado em `.num`, na ordem da tela, com o tamanho dele. */
const intervalos = (html: string) =>
  [...html.matchAll(/<span class="(num\b[^"]*)">(\d\d:\d\d:\d\d → \d\d:\d\d:\d\d)<\/span>/g)].map(
    ([, classes, texto]) => ({ texto, px: tamanhoEmPx(classes) }),
  );

const SUGESTOES: Corte['sugestoes_ia'] = [
  { modelo: 'claude', inicio_seg: 600, fim_seg: 1200, titulo: '' },
  { modelo: 'gemini', inicio_seg: 900, fim_seg: 1500, titulo: '' },
];

const CORTE = {
  id: 'c7',
  numero: 7,
  status: 'proposto',
  inicio_seg: 600,
  fim_seg: 1500,
  inicio_hms: '00:10:00',
  fim_hms: '00:25:00',
  origem_analise: 'claude+gemini',
  sugestoes_ia: SUGESTOES,
} as unknown as Corte;

const linha = () =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter>
          <CorteLinhaAp
            projetoId="p1"
            corte={CORTE}
            status={statusExportPendente({ corte_id: 'c7', numero: 7, titulo: 'Pedro II' })}
            onEnviarYoutube={() => {}}
            onInformarUrl={() => {}}
            onLiberarPublicacao={() => {}}
            podeSubir={false}
            podeDescer={false}
            reordenando={false}
            onMover={() => {}}
            enviando={false}
          />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );

describe('o tamanho do horário das sugestões', () => {
  it('na linha, o de cada IA não é maior que o do corte', () => {
    const [doCorte, ...dasIas] = intervalos(linha());
    expect(doCorte.texto).toBe('00:10:00 → 00:25:00');
    expect(dasIas.map((i) => i.texto)).toEqual(['00:10:00 → 00:20:00', '00:15:00 → 00:25:00']);
    for (const daIa of dasIas) expect(daIa.px).toBeLessThanOrEqual(doCorte.px);
  });

  it('no "Por que a IA escolheu", não é maior que o texto em volta', () => {
    const html = renderToStaticMarkup(<SugestoesDasIas sugestoes={SUGESTOES} />);
    expect(html).toContain('<span class="text-corpo text-fg">Claude');
    const horarios = intervalos(html);
    expect(horarios).toHaveLength(2);
    for (const horario of horarios) expect(horario.px).toBeLessThanOrEqual(tamanhoEmPx('text-corpo'));
  });
});
