import { readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { cenasEmGeracaoKey, useCenasEmGeracao } from '@/features/editor/useGeracoesDaIa';
import { PostModal } from '@/features/shorts/PostModal';
import { gerarPostKey } from '@/features/shorts/useShortsDoCorte';
import { ContextoDasIas } from '@/lib/iaPorEtapa';

// RN-89: cada botão de IA diz a etapa dele, e o "gerando…" sem clique aponta a IA dela.

vi.mock('@/components/ui/modal', () => ({ Modal: ({ children }: { children: ReactNode }) => children }));
vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: () => undefined }) }));

const FEATURES = join(__dirname, '../..');
const BOTOES: Record<string, string[]> = {
  'editor/avaliacao/AvaliacaoBrutoPanel.tsx': ['avaliacao_do_bruto'],
  'editor/fase1/TrechosList.tsx': ['trechos'],
  'editor/fase2/CenasPanel.tsx': ['cenas'],
  'metadata/CapaTikTokSlot.tsx': ['capa_tiktok'],
  'metadata/CapaYoutubeDoModal.tsx': ['thumbnail'],
  'metadata/MetadataCard.tsx': ['metadados'],
  'metadata/TextosDoCorte.tsx': ['metadados'],
  'projeto-detalhe/BotaoAnalisarLive.tsx': ['analise'],
  'projeto-detalhe/WorkspaceProjetoPage.tsx': ['trechos'],
  'shorts/CapaModal.tsx': ['capa_do_short'],
  'shorts/GanchoModal.tsx': ['gancho'],
  'shorts/PostModal.tsx': ['post_do_short'],
};

function telas(pasta: string): string[] {
  return readdirSync(pasta, { withFileTypes: true }).flatMap((item) => {
    const caminho = join(pasta, item.name);
    if (item.isDirectory()) return item.name === '__tests__' ? [] : telas(caminho);
    return item.name.endsWith('.tsx') ? [caminho] : [];
  });
}

describe('a etapa de cada botão de IA', () => {
  it('toda tela com botão de IA diz a etapa certa; tela nova entra na lista', () => {
    const achados = telas(FEATURES).flatMap((caminho) => {
      // Cada pedaço é um botão: vai do nome dele até o fim da abertura da tag.
      const botoes = readFileSync(caminho, 'utf-8').split(/<(?:AcaoDeIa|MenuDeIa)\b/).slice(1);
      if (!botoes.length) return [];
      const etapas = botoes.map((b) => /\betapa="(\w+)"/.exec(b.split('/>')[0])?.[1] ?? 'SEM ETAPA');
      return [[relative(FEATURES, caminho).replaceAll('\\', '/'), etapas]];
    });
    expect(Object.fromEntries(achados)).toEqual(BOTOES);
  });

  it('a página de padrões de capa passa a etapa pelo cabeçalho', () => {
    const pagina = readFileSync(join(FEATURES, 'thumbnail-padroes/ThumbnailPadroesPage.tsx'), 'utf-8');
    const cabecalho = readFileSync(join(FEATURES, '../upgrade/ScreenHeader.tsx'), 'utf-8');
    expect(pagina).toContain("etapa: 'padroes_de_thumbnail'");
    expect(cabecalho).toContain('etapa={a.ia.etapa}');
  });
});

describe('o "gerando…" de quem não clicou', () => {
  const NO_GEMINI = {
    cenas: { valor: 'gemini', ia: 'gemini' },
    post_do_short: { valor: 'gemini', ia: 'gemini' },
  } as const;
  const render = (qc: QueryClient, filho: ReactNode) =>
    renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <ContextoDasIas.Provider value={NO_GEMINI}>{filho}</ContextoDasIas.Provider>
      </QueryClientProvider>,
    );

  it('as cenas da cadeia aparecem com a IA da etapa', () => {
    const qc = new QueryClient();
    qc.setQueryData(cenasEmGeracaoKey('c1'), { corte_id: 'c1', em_geracao: true });
    const Mostra = () => <i>{useCenasEmGeracao('c1').provider}</i>;

    expect(render(qc, <Mostra />)).toBe('<i>gemini</i>');
  });

  it('o post escrito pelo Finalizar também', () => {
    const qc = new QueryClient();
    const escrita = qc.getMutationCache().build(qc, {
      mutationKey: gerarPostKey('s1'),
      mutationFn: () => new Promise(() => undefined),
    });
    void escrita.execute(undefined);

    const html = render(qc, <PostModal open onClose={() => undefined} short={{ id: 's1' } as never} />);

    expect(html).toMatch(/aria-label="Escrever o post do short com o Gemini" aria-busy="true"/);
    expect(html).toMatch(/aria-label="Escrever o post do short com o Claude" aria-busy="false"/);
  });
});
