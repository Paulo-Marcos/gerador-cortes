import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { TooltipProvider } from '@/components/ui/tooltip';
import type { RankingLive } from '../api';
import { RankingRow } from '../RankingLivesPage';

// D-1177 (auditoria da D-1176): a linha do ranking mostrava só o PRIMEIRO destaque do tom do
// público; antes do redesenho mostrava dois (D-941). Dois cabem: cada um é uma linha cortada.

const LIVE = (destaques: string[]) =>
  ({
    video_id: 'v1',
    titulo: 'Live 1',
    youtube_url: 'https://youtu.be/v1',
    thumbnail_url: '',
    data_publicacao: '2026-10-01T00:00:00Z',
    duracao_iso: 'PT1H',
    views: 1,
    likes: 1,
    comentarios: 1,
    sentimento_score: 7,
    sentimento_destaques: destaques,
    pontuacao_total: 50,
    componentes_pontuacao: {},
    embasamento: [],
    status: 'pendente',
  }) as unknown as RankingLive;

function linha(destaques: string[]) {
  const nada = () => undefined;
  return renderToStaticMarkup(
    <TooltipProvider>
      <table>
        <tbody>
          <RankingRow
            live={LIVE(destaques)}
            posicao={1}
            onBaixar={nada}
            onRejeitar={nada}
            onEntender={nada}
            baixando={false}
            rejeitando={false}
          />
        </tbody>
      </table>
    </TooltipProvider>,
  );
}

const citacoes = (html: string) => [...html.matchAll(/<li[^>]*>“([^”]*)”<\/li>/g)].map((m) => m[1]);

describe('D-1177 · os destaques do tom na linha do ranking', () => {
  it('mostra os dois primeiros destaques, cada um numa linha cortada', () => {
    const html = linha(['ótimo episódio', 'riram muito', 'terceiro fica de fora']);
    expect(citacoes(html)).toEqual(['ótimo episódio', 'riram muito']);
    expect(html.match(/<li class="[^"]*line-clamp-1/g)).toHaveLength(2);
  });

  it('com um só destaque, mostra um', () => {
    expect(citacoes(linha(['só este']))).toEqual(['só este']);
  });

  it('sem destaque, não desenha a lista', () => {
    expect(linha([])).not.toContain('<ul');
  });
});
