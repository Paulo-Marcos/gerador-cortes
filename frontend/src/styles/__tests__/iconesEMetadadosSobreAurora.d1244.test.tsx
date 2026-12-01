// D-1244 (DIRECAO §8.1): o que a D-1232 deixou sem medir sobre a aurora da capa.
//
// 1. Os ícones sem texto soltos na linha do topo, o "Voltar" e a busca: `fg-2` direto na
//    aurora (o voltar) ou sobre `vidro-2` (a busca). Com capa branca no Escuro, o pixel deu 1,65
//    e 1,8, contra o piso de 3:1 do que não é texto (WCAG 1.4.11).
// 2. Metadados COM metadado gerado: o formulário, as capas e a faixa do Desfazer. A D-1206 e a
//    D-1232 mediram só o estado vazio; preenchido, o pixel achou 30 itens abaixo do piso (54
//    com a janela alta), quase todos rótulo, contador e ajuda escritos direto na aurora.
//
// O modelo é o compartilhado (`pilhaSobreAurora.ts`, D-1233): cada texto soma a pilha de
// superfícies dos pais, com as cores do `tokens.css`, e REPROVA o que não conhece. O ícone vira
// um texto marcado com as classes do `<svg>`: pinta com a cor herdada (`currentColor`).
import type { ReactElement } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import { MetadataCard } from '@/features/metadata/MetadataCard';
import { metadataKey } from '@/features/metadata/useMetadataCard';
import type { Corte, MetadadoCorte } from '@/types/models';
import { LinhaDoTopo } from '@/upgrade/LinhaDoTopo';
import { PontaDaBarra } from '@/upgrade/PontaDaBarra';
import { descrever, pior, TEMAS, textosDo, type Texto } from './pilhaSobreAurora';

// A faixa do Desfazer aparece depois de um Regerar, que o HTML estático não dispara: a gaveta
// do corte já chega com a versão anterior oferecida.
vi.mock('@/features/metadata/versaoDoDesfazer', () => ({
  useVersaoDoDesfazer: () => ({
    desfazerIa: { titulo_youtube: 'O título de antes' },
    setDesfazerIa: () => {},
    versaoAntesDaIa: { current: null },
    dispensarDesfazer: () => {},
    terminarGeracao: () => null,
  }),
}));
vi.mock('@/upgrade/UpgradeChrome', async (original) => ({
  ...(await original<typeof import('@/upgrade/UpgradeChrome')>()),
  useDefinirChrome: () => {},
}));

const ICONE = '⟦ícone⟧';

/** O `<svg>` vira um texto com as classes dele: o modelo mede a cor herdada, como o traço. */
const iconesComoTexto = (html: string) =>
  html.replace(/<svg((?:"[^"]*"|[^">])*)>[\s\S]*?<\/svg>/g, (_svg, attrs: string) => {
    const classe = /\sclass="([^"]*)"/.exec(attrs)?.[1] ?? '';
    return `<span class="${classe}">${ICONE}</span>`;
  });

/** O `Selo` pinta por `--c` (a cor do tom): fundo a 13% e texto no tom. O modelo lê o mesmo em
 *  classes que ele conhece. */
const TOM_DO_SELO: Record<string, string> = {
  'fg-3': 'fg-3', 'fg-2': 'fg-2', info: 'info', aviso: 'aviso', ok: 'ok', erro: 'erro',
};
const selosLegiveis = (html: string) =>
  html.replace(/class="([^"]*\[--c:var\(--cc-([\w-]+)\)\][^"]*)"/g, (_m, classes: string, tom: string) => {
    const cor = TOM_DO_SELO[tom];
    if (!cor) throw new Error(`tom de selo que o teste não conhece: ${tom}`);
    const limpas = classes
      .split(/\s+/)
      .filter((c) => !/^\[--c:|^border-\[color-mix|^bg-\[color-mix|^text-\[color:var\(--c\)\]$/.test(c));
    return `class="${[...limpas, `bg-${cor}/13`, `text-${cor}`].join(' ')}"`;
  });

/** `bg-[color-mix(in_srgb,var(--cc-erro)_7%,transparent)]` (o botão de perigo) é o token `erro`
 *  com alfa de 7%, que o modelo lê como a classe `bg-` com o modificador de barra. */
const misturasLegiveis = (html: string) =>
  html.replace(
    /((?:[\w-]+:)*)(bg|text|border)-\[color-mix\(in_srgb,var\(--cc-([\w-]+)\)_(\d+)%,transparent\)\]/g,
    (_m, variantes: string, parte: string, token: string, pct: string) => `${variantes}${parte}-${token}/${pct}`,
  );

/** O campo em foco é um estado que o modelo não mede. Sai só a cor de foco que o teste conhece,
 *  a do `Textarea` (`iris` a 5%: o fundo sobe 5% para o roxo, e o texto continua em `fg`); qualquer
 *  outra cor de foco fica na classe e o modelo a reprova, como manda a D-1233. */
const FOCO_CONHECIDO = ' focus-visible:bg-iris/5';
const semCorDeFoco = (html: string) => html.split(FOCO_CONHECIDO).join('');

const html = (conteudo: ReactElement, meta: MetadadoCorte | null = META) => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  qc.setQueryData(metadataKey('c1'), meta);
  return semCorDeFoco(misturasLegiveis(selosLegiveis(
    iconesComoTexto(
      renderToStaticMarkup(
        <QueryClientProvider client={qc}>
          <ToastProvider>
            <TooltipProvider>
              <MemoryRouter>{conteudo}</MemoryRouter>
            </TooltipProvider>
          </ToastProvider>
        </QueryClientProvider>,
      ),
    ),
  )));
};

/** Controle desabilitado não tem piso de contraste (WCAG 1.4.3 e 1.4.11). */
const desabilitado = (t: Texto) =>
  t.elementos.some((e) => 'disabled' in e.atributos || e.atributos['aria-disabled'] === 'true');

/** Os textos e os ícones medidos, com o piso de cada um. */
function medidos(markup: string) {
  return textosDo(markup)
    .filter((t) => !desabilitado(t))
    .map((t) => ({ achado: t, piso: t.texto === ICONE ? 3 : 4.5 }));
}

function conferirTudo(markup: string, minimo: { icones: number; textos: number }) {
  const itens = medidos(markup);
  it('o teste acha o que a tela desenha', () => {
    expect(itens.filter((i) => i.piso === 3).length).toBeGreaterThanOrEqual(minimo.icones);
    expect(itens.filter((i) => i.piso === 4.5).length).toBeGreaterThanOrEqual(minimo.textos);
  });
  it.each(Object.entries(TEMAS))('tema %s: cada texto passa 4,5:1 e cada ícone 3:1, com qualquer capa', (_nome, t) => {
    const reprovados = itens
      .map(({ achado, piso }) => ({ onde: descrever(achado), medida: pior(t, achado), piso }))
      .filter(({ medida, piso }) => medida < piso)
      .map(({ onde, medida, piso }) => `${medida.toFixed(2)} < ${piso} · ${onde}`);
    expect(reprovados).toEqual([]);
  });
}

// ── 1. a linha do topo ───────────────────────────────────────────
describe('D-1244 · a linha do topo: o voltar e a busca', () => {
  const markup = html(
    <>
      <LinhaDoTopo trilha={[{ texto: 'Biblioteca', to: '/' }, { texto: 'Live' }]} />
      <PontaDaBarra comTexto={false} onAbrirBusca={() => {}} />
    </>,
  );
  it('desenha o voltar e a busca em ícone', () => {
    expect(markup).toContain('aria-label="Voltar para Biblioteca"');
    expect(markup).toContain('aria-label="Buscar live, tela ou ação"');
  });
  conferirTudo(markup, { icones: 2, textos: 0 });
});

// ── 2. Metadados com metadado gerado ─────────────────────────────
const CORTE = {
  id: 'c1',
  projeto_id: 'p1',
  numero: 1,
  status: 'aprovado',
  titulo_proposto: 'Como escolher o tema do ano',
  inicio_seg: 320,
  fim_seg: 940,
  inicio_hms: '00:05:20',
  fim_hms: '00:15:40',
  is_fire: false,
  is_leitura: false,
} as unknown as Corte;

const META = {
  id: 'm1',
  corte_id: 'c1',
  is_fire: false,
  titulo_youtube: 'Como escolher o tema do ano: o que funcionou na prática',
  descricao_youtube: 'Neste corte falamos de planejamento.\n\n00:00 Abertura\n02:10 O ponto principal',
  tags_youtube: ['planejamento', 'canal'],
  opcoes_titulo: ['Como escolher o tema do ano', 'O plano que dura o ano'],
  opcoes_texto_capa: ['PLANO DO ANO', 'DIGA NÃO'],
  texto_capa: 'PLANO DO ANO',
  prompt_thumbnail: 'Capa: fundo branco, texto grande.',
  thumbnail_path: 'thumbnail.png',
  thumbnail_tiktok_path: 'thumbnail_tiktok.png',
  etiqueta_tiktok: 'Plano do ano',
  prompt_capa_tiktok: 'Capa vertical.',
  canal_credito: 'Canal',
} as unknown as MetadadoCorte;

describe('D-1244 · Metadados com metadado gerado (a tela, sobre a aurora)', () => {
  const markup = html(<MetadataCard projetoId="p1" cut={CORTE} canal="Seu Canal" />);
  it('desenha o formulário, as capas e a faixa do Desfazer', () => {
    for (const texto of ['Título do YouTube', 'Texto da capa', 'Capa do YouTube', 'Capa do TikTok', 'Como aparece no YouTube'])
      expect(markup).toContain(texto);
    expect(markup).toContain('A IA reescreveu');
  });
  conferirTudo(markup, { icones: 10, textos: 25 });
});

// Com sugestões salvas, o "Influenciar a capa" acende (`iris-suave`) e abre o campo.
describe('D-1244 · Metadados com sugestões para a capa', () => {
  const comDica = { ...CORTE, hints_thumbnail: 'O convidado de óculos à esquerda' } as Corte;
  const markup = html(<MetadataCard projetoId="p1" cut={comDica} canal="Seu Canal" />);
  it('o "Influenciar a capa" aparece aceso, com a sugestão', () => {
    expect(markup).toContain('com sugestões salvas');
    expect(markup).toContain('O convidado de óculos à esquerda');
  });
  conferirTudo(markup, { icones: 10, textos: 25 });
});
