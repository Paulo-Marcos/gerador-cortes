// Issue 569: a voz também se lê no item realçado. O fundo do item ativo ou marcado (`vidro-2`, `vidro-3`,
// `iris-suave`) já é mais perto da voz, e o tingido dela soma por cima: com as vozes novas, o motivo do trecho,
// a contagem do gancho e o "pronta" do render caíam abaixo de 4,5:1. A saída é uma base opaca (`painel`) atrás
// do selo, como a da lista de cortes. A tela é montada e o fundo se compõe de fora para dentro, pelas classes:
// tirar a base, ou escurecer a voz, reprova.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { PELE_FLUTUANTE } from '@/components/ui/superficie-flutuante';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import { LinhaDoTrecho } from '@/features/editor/fase1/LinhaDoTrecho';
import { RenderStepsModal } from '@/features/post-production/RenderStepsModal';
import { GanchoModal } from '@/features/shorts/GanchoModal';
import type { ShortSugerido } from '@/features/shorts/shortsApi';
import type { Desvio, PipelineStatusResponse } from '@/types/models';
import { contraste, sobre, TEMAS, textosDo, type Elemento, type Rgb, type Tema } from './pilhaSobreAurora';

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/features/shorts/PalcoPrevia', () => ({ PalcoPrevia: () => null }));
vi.mock('@/features/shorts/GanchoPrevia', () => ({ GanchoPrevia: () => null }));

const PISO = 4.5;
const solida = (t: Tema, token: string) => t.cor(token).slice(0, 3) as Rgb;

const montar = (no: ReactNode) =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <TooltipProvider>{no}</TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );

/** O valor de `--nome` no `style` ou na classe `[--nome:...]` do elemento. */
const variavel = (e: Elemento, nome: string) =>
  new RegExp(`(?:^|[;\\s])${nome}:([^;]+)`).exec(e.estilo)?.[1] ??
  e.classes.map((c) => new RegExp(`^\\[${nome}:(.+)\\]$`).exec(c)?.[1]).find(Boolean) ??
  '';
const tokenDe = (valor: string) => /var\(--cc-([\w-]+)\)/.exec(valor)?.[1] ?? '';
/** O roxo suave é um token que já traz a mistura escrita, igual nos três temas. */
const ROXO_SUAVE = /--cc-violeta-suave:\s*([^;]+);/.exec(readFileSync(resolve(__dirname, '../tokens.css'), 'utf-8'))?.[1] ?? '';
const FUNDOS: Record<string, string> = {
  'bg-painel': 'painel', 'bg-painel-solido': 'painel-solido', 'bg-pop': 'pop', 'bg-poco': 'poco',
  'bg-vidro': 'vidro', 'bg-vidro-2': 'vidro-2', 'bg-vidro-3': 'vidro-3', 'bg-iris-suave': 'iris-suave',
};

/** O fundo do elemento sobre o que já está atrás dele. Classe de fundo que a conta não conhece reprova. */
function pintar(t: Tema, e: Elemento, atras: Rgb): Rgb {
  const classe = e.classes.find((c) => c.startsWith('bg-') && c !== 'bg-transparent');
  if (!classe) return atras;
  if (FUNDOS[classe]) return sobre(t.cor(FUNDOS[classe]), atras);
  const pedida = classe === 'bg-[var(--fundo)]' ? variavel(e, '--fundo') : classe.replace('var(--c)', variavel(e, '--c'));
  const mistura = tokenDe(pedida) === 'violeta-suave' ? ROXO_SUAVE : pedida;
  const forca = /[_\s](\d+)%/.exec(mistura)?.[1];
  if (!forca) throw new Error(`fundo que a conta não conhece: ${classe}`);
  return sobre([...solida(t, tokenDe(mistura)), Number(forca) / 100], atras);
}

/** A cor do texto: a última que um dos pais declara, em classe ou por variável. */
function vozDo(elementos: Elemento[]): string {
  for (const e of [...elementos].reverse()) {
    const porVariavel = e.classes.map((c) => /^text-\[color:var\((--\w+)\)\]$/.exec(c)?.[1]).find(Boolean);
    if (porVariavel) return tokenDe(variavel(e, porVariavel));
    const direta = e.classes.map((c) => /^text-(ok|aviso|info|erro|fire)$/.exec(c)?.[1]).find(Boolean);
    if (direta) return direta;
  }
  return '';
}

/** O contraste do texto `rotulo` no HTML, com `base` por trás de tudo. */
function medir(html: string, rotulo: string, base: string, t: Tema) {
  const achados = textosDo(html).filter((x) => x.texto === rotulo && vozDo(x.elementos));
  expect(achados.length, `"${rotulo}" na cor de uma voz`).toBeGreaterThan(0);
  return achados.map(({ elementos }) => {
    const fundo = elementos.reduce((atras, e) => pintar(t, e, atras), solida(t, base));
    return contraste(solida(t, vozDo(elementos)), fundo);
  });
}

const temas = Object.entries(TEMAS);
const BASE_DO_DIALOGO = /\bbg-([\w-]+)/.exec(PELE_FLUTUANTE)?.[1] ?? '';

const TRECHOS = ([['tangente', 'tangente'], ['repeticao', 'repeticao'], ['imprecisao', 'impreciso'], ['chat', 'chat'], ['tom', 'fora do tom']] as const)
  .flatMap(([categoria, rotulo]) => [{ categoria, rotulo, ativo: false }, { categoria, rotulo, ativo: true }]);

describe('o motivo do trecho no editor', () => {
  it.each(TRECHOS)('$rotulo, ativo: $ativo', ({ categoria, rotulo, ativo }) => {
    const desvio = { inicio_hms: '00:01:00', fim_hms: '00:01:10', motivo: 'x', origem: 'claude', categoria } as Desvio;
    const html = montar(<LinhaDoTrecho desvio={desvio} ativo={ativo} linhas={[]} onSeek={() => {}} onRiscar={() => {}} />);
    for (const [nome, t] of temas) {
      expect(Math.min(...medir(html, rotulo, 'painel', t)), nome).toBeGreaterThanOrEqual(PISO);
    }
  });
});

describe('a contagem da variação escolhida, no gancho', () => {
  it.each([
    ['curta', 'Ninguém conta'],
    ['longa', Array.from({ length: 30 }, () => 'palavra').join(' ')],
  ])('%s', (_caso, texto) => {
    const short = {
      id: 's1', numero: 1, titulo: 'Um', inicio_seg: 0, fim_seg: 30, duracao_seg: 30, gancho_tela: texto,
      gancho_sugestoes: [texto], segmentos: [], ajustes_palco: {}, recortes_palco: {}, moldura: 'palco',
    } as unknown as ShortSugerido;
    const html = montar(
      <GanchoModal open onClose={() => {}} short={short} plano={null} video={{ current: null }} palavras={[]} ocupado={false} padrao={null} onGravar={() => undefined} />,
    );
    for (const [nome, t] of temas) {
      expect(Math.min(...medir(html, `${texto.split(' ').length}p`, BASE_DO_DIALOGO, t)), nome).toBeGreaterThanOrEqual(PISO);
    }
  });
});

it('o "pronta" da etapa marcada, no que renderizar', () => {
  const status = { fases: { grade: true, overlays: true, encode: true } } as unknown as PipelineStatusResponse;
  const html = montar(<RenderStepsModal open status={status} onClose={() => {}} onConfirm={() => {}} />);
  for (const [nome, t] of temas) {
    expect(Math.min(...medir(html, 'pronta', BASE_DO_DIALOGO, t)), nome).toBeGreaterThanOrEqual(PISO);
  }
});

// As outras superfícies em que a tela põe texto de voz, sem precisar da base opaca.
describe.each(temas)('as superfícies que já bastam (%s)', (_nome, t) => {
  it.each(['bg', 'painel', 'poco', 'pop'])('o tingido de 13%% sobre %s', (fundo) => {
    const razoes = ['ok', 'aviso', 'info', 'erro'].map((voz) =>
      contraste(solida(t, voz), sobre([...solida(t, voz), 0.13], solida(t, fundo))));
    expect(Math.min(...razoes)).toBeGreaterThanOrEqual(PISO);
  });

  it.each([
    ['a ação que espera você, na linha marcada', 'aviso', 'painel'],
    ['o modo do intervalo ativo, no layout do YouTube', 'info', 'vidro-2'],
  ])('%s', (_peca, voz, fundo) => {
    expect(contraste(solida(t, voz), sobre(t.cor('iris-suave'), solida(t, fundo)))).toBeGreaterThanOrEqual(PISO);
  });
});
