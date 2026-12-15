// D-1289: publicar é uma das três decisões do operador, e andamento não acende nada. O
// `destaqueNasTelas.d1289` cobre o ok e as cenas; este cobre a publicação na linha, no medidor e entre a
// casa e o cartão, que leem a mesma live e não podem se contradizer; e o contorno do corte aberto no mapa.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { MapaDaLive } from '@/components/ui/mapa-da-live';
import { ToastProvider } from '@/components/ui/toaster';
import { esperaVoce } from '@/features/projeto-detalhe/leituraDoMapa';
import { ProjetoCardAp } from '@/features/projetos/ProjetoCardAp';
import { casaEsperaVoce } from '@/features/projetos/regrasDaBiblioteca';
import { projeto } from '@/features/projetos/__tests__/fixtures/projetoDaSala';
import { MedidorDeEtapas } from '@/components/ui/medidor-de-etapas';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import type { Projeto, StatusExportCorte } from '@/types/models';
import { montarTira } from '../tiraDoCorte';

const desenhar = (no: ReactNode) =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter>{no}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );

const classes = (html: string, marca: RegExp) => {
  const etiqueta = [...html.matchAll(/<[a-z][^>]*>/g)].map((m) => m[0]).find((e) => marca.test(e));
  if (!etiqueta) throw new Error(`nada casa com ${marca}`);
  return (/class="([^"]*)"/.exec(etiqueta)?.[1] ?? '').split(/\s+/);
};

const TUDO: Partial<StatusExportCorte> = {
  raw_pronto: true, cenas_geradas: true, cenas_validadas: true, grade_pronta: true,
  overlays_prontos: true, video_pronto: true, thumbnail_pronta: true, metadados_completos: true,
};

describe('a etapa atual do medidor', () => {
  const tiraDe = (status: Partial<StatusExportCorte>) =>
    montarTira({ ...statusExportPendente({ corte_id: 'c1', numero: 1, titulo: 'X' }), ...status });

  it.each([
    ['publicar no YouTube', TUDO, true],
    ['completar metadados', { ...TUDO, metadados_completos: false }, false],
    ['gerar capa', { ...TUDO, thumbnail_pronta: false }, false],
    ['renderizar final', { ...TUDO, video_pronto: false }, false],
    ['renderizar overlays', { ...TUDO, video_pronto: false, overlays_prontos: false }, false],
  ] as const)('%s', (verbo, status, decisao) => {
    const tira = tiraDe(status);
    expect(tira.proxima?.verbo).toBe(verbo);
    expect(classes(renderToStaticMarkup(<MedidorDeEtapas tira={tira} />), /data-estado="agora"/).includes('bg-aviso')).toBe(decisao);
    expect(esperaVoce('aprovado', verbo)).toBe(decisao);
  });
});

describe('a casa e o cartão dizem a mesma coisa da mesma live', () => {
  const PRONTA = { total_cortes: 4, total_aprovados: 4, total_video_pronto: 4, total_com_meta: 4 };
  const LIVES: [string, Partial<Projeto>, boolean][] = [
    ['publicada em parte, com corte pronto para subir', { ...PRONTA, total_publicados: 2 }, true],
    ['publicada em parte, com corte por renderizar', { ...PRONTA, total_video_pronto: 2, total_com_meta: 2, total_publicados: 2 }, false],
    ['limpa, com o vídeo do Fire para subir', { ...PRONTA, arquivos_limpos: true, fires_pendentes: 1, total_publicados: 3 }, true],
    ['limpa, com o short do Fire por fazer', { ...PRONTA, arquivos_limpos: true, fires_pendentes: 1, total_publicados: 4 }, false],
    ['analisada sem nenhum corte', { total_cortes: 0 }, false],
  ];

  it.each(LIVES)('%s', (_caso, numeros, decisao) => {
    const cartao = desenhar(<ProjetoCardAp projeto={projeto(numeros)} />);
    expect(classes(cartao, /data-variant="link-de-acao"/).includes('text-aviso')).toBe(decisao);
    expect(casaEsperaVoce([projeto(numeros)])).toBe(decisao);
    if (!decisao) expect(cartao).not.toContain('data-tom="convite"');
  });
});

it('o corte aberto no mapa tem contorno cheio, com vão, e o foco do teclado fica por fora dele', () => {
  const html = renderToStaticMarkup(
    <MapaDaLive duracaoSeg={3600} abertoId="a" cortes={[{ id: 'a', numero: 1, nome: 'A', inicioSeg: 0, fimSeg: 600, estado: 'pronto' }]} />,
  );
  const aberto = (c: string) => `aria-[current=true]:${c}`;
  expect(classes(html, /data-corte="a"/)).toEqual(
    expect.arrayContaining([aberto('ring-2'), aberto('ring-offset-2'), aberto('focus-visible:outline-offset-[6px]')]),
  );
});
