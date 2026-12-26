import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { OverflowMenuItem } from '@/components/ui/overflow-menu';
import { ToastProvider } from '@/components/ui/toaster';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import type { StatusExportCorte } from '@/types/models';
import type { PendenciaDePublicacao, PendenciasDaFila } from '@/features/shorts/loteApi';
import { vivasForaDoCartao } from '@/features/shorts/pendencias';
import type { LotePublicacao } from '@/features/shorts/shortsApi';
import { avaliarProntidaoPublicacao } from '../prontidaoPublicacao';
import { faltaSoACapa } from '../envioSemCapa';
import { cortesParaYoutube, destinosPublicados } from '../listasDePublicacao';

// RN-67: o envio que parou no meio. O YouTube pode ter o vídeo, então a tela deixa de oferecer
// o envio e dá as duas saídas: informar a URL, ou liberar.

const h = vi.hoisted(() => ({
  menu: [] as OverflowMenuItem[],
  acao: undefined as (() => void) | undefined,
}));
vi.mock('@/components/ui/overflow-menu', () => ({
  OverflowMenu: ({ items }: { items: OverflowMenuItem[] }) => {
    h.menu = items;
    return null;
  },
}));
vi.mock('@/components/ui/link-de-acao', () => ({
  LinkDeAcao: ({ onClick, children }: { onClick: () => void; children: React.ReactNode }) => {
    h.acao = onClick;
    return <button type="button">{children}</button>;
  },
}));
vi.mock('@/components/ui/dialog', () => ({
  Dialog: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

const { CorteLinhaAp } = await import('../CorteLinhaAp');
const { LiberarPublicacaoDialog } = await import('../DialogosDaLinha');

const pronto = (campos: Partial<StatusExportCorte> = {}): StatusExportCorte =>
  statusExportPendente({
    corte_id: 'c1',
    numero: 1,
    titulo: 'O corte',
    video_pronto: true,
    thumbnail_pronta: true,
    metadados_completos: true,
    pronto_publicar: true,
    ...campos,
  });
const interrompido = (campos: Partial<StatusExportCorte> = {}) =>
  pronto({ youtube_envio_interrompido: true, ...campos });

const informar = vi.fn();
const liberar = vi.fn();
const enviar = vi.fn();

function linha(status: StatusExportCorte) {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <ToastProvider>
          <CorteLinhaAp
            projetoId="p1"
            corte={undefined}
            status={status}
            podeSubir={false}
            podeDescer={false}
            reordenando={false}
            enviando={false}
            onMover={vi.fn()}
            onEnviarYoutube={enviar}
            onInformarUrl={informar}
            onLiberarPublicacao={liberar}
          />
        </ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const noMenu = (rotulo: string) => h.menu.find((item) => item.label === rotulo);

beforeEach(() => vi.clearAllMocks());

describe('a linha do corte com o envio interrompido', () => {
  it('diz o que houve e não oferece enviar', () => {
    const html = linha(interrompido());
    expect(html).toContain('envio interrompido, confira no YouTube antes de repetir');
    expect(html).toContain('>Interrompido<');
    expect(html).not.toContain('Enviar ao YouTube');
  });

  it('o botão informa a URL, e o "⋯" libera', () => {
    linha(interrompido());
    h.acao?.();
    noMenu('Liberar publicação')?.onClick?.();
    expect(informar).toHaveBeenCalledTimes(1);
    expect(liberar).toHaveBeenCalledTimes(1);
    expect(enviar).not.toHaveBeenCalled();
  });

  it('sem interrupção, a linha segue oferecendo o envio', () => {
    const html = linha(pronto());
    expect(html).toContain('Enviar ao YouTube');
    expect(html).not.toContain('nterrompido');
    expect(noMenu('Liberar publicação')).toBeUndefined();
  });
});

describe('as listas de envio', () => {
  it('o interrompido não entra no lote do YouTube', () => {
    expect(cortesParaYoutube([interrompido(), pronto({ corte_id: 'c2' })]).map((c) => c.corte_id)).toEqual(['c2']);
  });

  it('nem é oferecido sem capa', () => {
    expect(faltaSoACapa(pronto({ thumbnail_pronta: false }))).toBe(true);
    expect(faltaSoACapa(interrompido({ thumbnail_pronta: false }))).toBe(false);
  });
});

describe('a prontidão da live', () => {
  it('só com o interrompido, não há lote a liberar', () => {
    expect(avaliarProntidaoPublicacao([interrompido()], new Map())).toMatchObject({ total: 0, liberado: false });
  });

  it('o interrompido não segura os outros', () => {
    const cortes = [interrompido(), pronto({ corte_id: 'c2' })];
    expect(avaliarProntidaoPublicacao(cortes, new Map())).toMatchObject({ total: 1, liberado: true });
  });
});

describe('o short por conferir, na Fila', () => {
  const vivas = [{ id: 'r1', lote_id: 'l1', estado: 'conferir' }] as PendenciaDePublicacao[];
  const pendencias = { prazo_dias: 14, vivas, fora: [] } as PendenciasDaFila;
  const lote = (terminou: boolean) => ({ lote_id: 'l1', terminou }) as LotePublicacao;

  it('com o lote terminado, aparece na lista, onde mora o Dispensar', () => {
    expect(vivasForaDoCartao(pendencias, lote(true))).toHaveLength(1);
  });

  it('com o lote rodando, fica só no cartão', () => {
    expect(vivasForaDoCartao(pendencias, lote(false))).toEqual([]);
  });
});

describe('liberar o interrompido', () => {
  const dialogo = (corte: StatusExportCorte) =>
    renderToStaticMarkup(
      <LiberarPublicacaoDialog
        corte={corte}
        destino={null}
        setDestino={vi.fn()}
        aoFechar={vi.fn()}
        aoLiberar={vi.fn()}
      />,
    );

  it('o YouTube é o destino, e a janela avisa do vídeo em dobro', () => {
    expect(destinosPublicados(interrompido())).toEqual([
      { destino: 'youtube', rotulo: 'YouTube', detalhe: 'envio interrompido' },
    ]);
    expect(dialogo(interrompido())).toContain('publica em dobro');
  });

  it('no corte publicado, a janela segue falando do vídeo que saiu do ar', () => {
    const html = dialogo(pronto({ youtube_url_publicado: 'https://youtu.be/x' }));
    expect(html).toContain('saiu do ar');
    expect(html).not.toContain('em dobro');
  });
});
