import { Children, isValidElement, type ReactElement, type ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { OverflowMenu, type OverflowMenuItem } from '@/components/ui/overflow-menu';
import type { FireComBruto } from '../shortsApi';

// Com todos os shorts aprovados no YouTube, TikTok e Instagram, o selo "Tem pronto" vira
// "Apto a finalizar" e o clique finaliza. Continua sendo o operador quem declara (RN-17).

const h = vi.hoisted(() => ({ mutate: vi.fn(), isPending: false, navegar: vi.fn() }));
vi.mock('react-router-dom', async (original) => ({
  ...(await original<typeof import('react-router-dom')>()),
  useNavigate: () => h.navegar,
}));
vi.mock('../useShortsDoCorte', async (original) => ({
  ...(await original<typeof import('../useShortsDoCorte')>()),
  useMarcarFinalizado: () => h,
}));

const { LinhaDoFire, SeloDaLinha } = await import('../LinhaDoFire');
const { seloDoFire } = await import('../seloDoFire');

const REDES = ['youtube_shorts', 'tiktok', 'instagram_reels'];
const redes = (completas: number) => REDES.map((plataforma, i) => ({ plataforma, publicados: i < completas ? 2 : 1, completa: i < completas }));
const contagem = (extra: Partial<FireComBruto['shorts']> = {}) => ({ total: 3, sugerido: 0, aprovado: 0, rejeitado: 1, renderizado: 2, ...extra });
const fire = (extra: Partial<FireComBruto> = {}) =>
  ({
    corte_id: 'c1', numero: 1, titulo: 'O corte um', projeto_id: 'p1', projeto_titulo: 'Live', tema_central: '', duracao_seg: 95, bruto_mb: 42,
    tem_bruto: true, live_em_disco: true, is_fire: true, indicado: false, finalizado_em: null, tem_edicao: true, tem_video_final: false,
    capa_path: '', redes: redes(3), shorts: contagem(), ...extra,
  }) as FireComBruto;

beforeEach(() => {
  h.mutate.mockClear();
  h.navegar.mockClear();
  h.isPending = false;
});

describe('quando o selo vira "Apto a finalizar"', () => {
  it('tudo aprovado está nas três redes', () => {
    expect(seloDoFire(fire())).toMatchObject({ tom: 'convite', rotulo: 'Apto a finalizar', finaliza: true });
  });

  it('o bruto já saiu do disco: não há o que regerar, segue apto', () => {
    expect(seloDoFire(fire({ tem_bruto: false })).rotulo).toBe('Apto a finalizar');
  });

  it.each([
    ['falta uma rede', { redes: redes(2) }, 'Tem pronto'],
    ['há aprovado que ainda não foi renderizado', { shorts: contagem({ aprovado: 1 }) }, 'Tem pronto'],
    ['a API não mandou as redes', { redes: [] }, 'Tem pronto'],
    ['já foi finalizado', { finalizado_em: '2026-12-24' }, 'Finalizado'],
  ])('%s: não vira', (_caso, extra, rotulo) => {
    const selo = seloDoFire(fire(extra as Partial<FireComBruto>));
    expect(selo.rotulo).toBe(rotulo);
    expect(selo.finaliza).toBeUndefined();
  });
});

type Elemento = ReactElement<Record<string, unknown>>;
const todos = (no: ReactNode): Elemento[] =>
  Children.toArray(no).flatMap((filho) => (isValidElement<Record<string, unknown>>(filho) ? [filho, ...todos(filho.props.children as ReactNode)] : []));

function linha(f: FireComBruto) {
  let arvore: ReactNode;
  function Sonda() {
    arvore = LinhaDoFire({ fire: f, liveRodando: false });
    return arvore;
  }
  const html = renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <Sonda />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { html, elementos: todos(arvore) };
}

describe('o clique no selo', () => {
  it('finaliza o corte', () => {
    const { html, elementos } = linha(fire());
    expect(html).toMatch(/<button[^>]*title="[^"]*clique para finalizar[^"]*"[^>]*><span[^>]*data-tom="convite"/);
    const selo = elementos.find((e) => e.type === SeloDaLinha)!;
    const botao = (SeloDaLinha(selo.props as never) as Elemento).props as { onClick: () => void };
    botao.onClick();
    expect(h.mutate).toHaveBeenCalledExactlyOnceWith({ corteId: 'c1', finalizado: true });
  });

  it('parado, parece botão: contorno do destaque, ícone de finalizar, foco e nome com o corte', () => {
    const botao = /<button[^>]*aria-label="Apto a finalizar: finalizar O corte um"[^>]*>.*?<\/button>/s.exec(linha(fire()).html)?.[0] ?? '';
    expect(botao).toContain('shadow-feixe');
    expect(botao).toContain('lucide-check-check');
    expect(botao).toContain('focus-visible:outline-foco');
    expect(linha(fire({ redes: redes(1) })).html).not.toMatch(/shadow-feixe|lucide-check-check/);
  });

  it('com a gravação em voo, não clica de novo', () => {
    h.isPending = true;
    expect(linha(fire()).html).toMatch(/<button[^>]*disabled=""[^>]*><span[^>]*data-tom="convite"/);
  });

  it('"Tem pronto" continua sendo só um selo', () => {
    expect(linha(fire({ redes: redes(1) })).html).not.toMatch(/<button[^>]*><span[^>]*data-tom=/);
  });
});

describe('a linha marca de onde se saiu', () => {
  it('o título e o "Abrir workspace" levam a marca que faz a seta voltar à lista', () => {
    const links = linha(fire()).elementos.filter((e) => typeof e.props.to === 'string');
    expect(links.map((l) => [l.props.to, l.props.state])).toEqual([
      ['/shorts/c1', { vindoDaLista: true }],
      ['/shorts/c1/workspace', { vindoDaLista: true }],
    ]);
  });

  it('o "Editar a curadoria" do ⋯ também', () => {
    const menu = linha(fire()).elementos.find((e) => e.type === OverflowMenu)!;
    (menu.props.items as OverflowMenuItem[]).find((i) => i.label === 'Editar a curadoria')!.onClick!();
    expect(h.navegar).toHaveBeenCalledExactlyOnceWith('/shorts/c1', { state: { vindoDaLista: true } });
  });
});
