import { vi, afterEach, describe, expect, it } from 'vitest';
import { QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { campo, clienteSemRede, fecharNoX, perguntou, provarDescarte, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { assentar, montarComElementos, No } from '@/components/ui/__tests__/domDeElementos';
import { Modal } from '@/components/ui/modal';
import { ToastProvider } from '@/components/ui/toaster';
import { ThumbnailHintsEditor } from '@/components/ThumbnailHintsEditor';
import type { Corte, StatusExportCorte } from '@/types/models';
import { EstiloDaCapaModal } from '../EstiloDaCapaModal';
import { MetadadosDoCorteModal } from '../MetadadosDoCorteModal';
import { MetadataModal } from '../MetadataModal';
import { PromptImportModal } from '../PromptImportModal';
import { ThumbnailAvaliacaoPanel } from '../ThumbnailAvaliacaoPanel';
import { escDeOutroModal } from '../useFocoDoModal';

// D-1208: os diálogos de metadados e capa com campo. Intocados, fecham direto; mexidos,
// perguntam. Os textos que salvam ao sair do campo não entram na conta.

// Nada de rede: um teste de tela nunca fala com um backend que esteja de pé.
vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('react-dom', async (original) => ({
  ...(await original<typeof import('react-dom')>()),
  createPortal: (no: unknown) => no,
}));
// O cartão inteiro puxa meia dúzia de consultas; o que se perde nele ao fechar é o que
// só grava no botão, e a "influência da capa" é o campo de verdade que prova a ligação.
vi.mock('../MetadataCard', async () => {
  const { ThumbnailHintsEditor: Influencia } = await import('@/components/ThumbnailHintsEditor');
  return { MetadataCard: () => <Influencia corteId="c1" defaultOpen salvar={() => Promise.resolve()} /> };
});
vi.mock('@/upgrade/TiraDoCorteAp', () => ({ TiraDoCorteAp: () => null }));
vi.mock('../PreviaDaCapa', () => ({ PreviaDaCapa: () => null }));
vi.mock('../PresetsDaCapa', () => ({ PresetsDaCapa: () => null }));
vi.mock('../ControlesDaCapa', () => ({
  ComponentesDaCapa: () => null,
  EscolhaDoEstilo: ({ rascunho, onMudar }: { rascunho: { fundo?: string }; onMudar: (r: object) => void }) => (
    <input name="fundo" value={rascunho.fundo ?? ''} onChange={(e) => onMudar({ ...rascunho, fundo: e.target.value })} />
  ),
}));

const corte = { id: 'c1', numero: 1, titulo_proposto: 'Um corte' } as unknown as Corte;
const nada = () => undefined;

const mexerNaInfluencia = (t: Tela) => t.digitar(campo(t, 'hints'), 'mais tensão');
const influencia = (t: Tela) => campo(t, 'hints').props.value;

provarDescarte('metadados na tela final (a influência da capa)', {
  dialogo: (fechar) => <MetadataModal open projetoId="p1" corte={corte} onClose={fechar} />,
  mexer: mexerNaInfluencia,
  valor: influencia,
  mexido: 'mais tensão',
});

provarDescarte('influência da capa em qualquer caixa', {
  dialogo: (fechar) => (
    <Modal open onClose={fechar} title="t">
      <ThumbnailHintsEditor corteId="c1" defaultOpen salvar={() => Promise.resolve()} />
    </Modal>
  ),
  mexer: mexerNaInfluencia,
  valor: influencia,
  mexido: 'mais tensão',
});

provarDescarte('avaliação da capa (o comentário não registrado)', {
  dialogo: (fechar) => (
    <Modal open onClose={fechar} title="t">
      <ThumbnailAvaliacaoPanel corteId="c1" />
    </Modal>
  ),
  mexer: async (t) => {
    await t.disparar(t.botao('Detalhar critérios'), 'onClick');
    await t.digitar(campo(t, 'comentario'), 'rosto cortado');
  },
  valor: (t) => campo(t, 'comentario').props.value,
  mexido: 'rosto cortado',
});

provarDescarte('importar o resultado da IA', {
  dialogo: (fechar) => <PromptImportModal corteId="c1" kind="metadata" onClose={fechar} onImported={nada} />,
  mexer: async (t) => {
    await t.disparar(t.botao('ver resposta'), 'onClick');
    await t.digitar(campo(t, 'resposta'), '{"titulo":"x"}');
  },
  valor: (t) => campo(t, 'resposta').props.value,
  mexido: '{"titulo":"x"}',
});

provarDescarte('estilo da capa do TikTok', {
  dialogo: (fechar) => <EstiloDaCapaModal open onClose={fechar} etiqueta="Texto" />,
  semear: (qc) => qc.setQueryData(['capa-tiktok-estilo', 'sem-corte'], { salvo: { fundo: 'azul' }, arte: '' }),
  mexer: (t) => t.digitar(campo(t, 'fundo'), 'verde'),
  valor: (t) => campo(t, 'fundo').props.value,
  mexido: 'verde',
});

describe('metadados do corte na lista: a caixa própria também pergunta (D-1208)', () => {
  let tela: Tela;
  const fechou = vi.fn();
  const teclas = new Set<(e: object) => void>();
  const status = { corte_id: 'c1', numero: 1, titulo: 'Um corte' } as unknown as StatusExportCorte;

  async function abrir() {
    // A caixa foca o primeiro botão ao abrir; o DOM de mentira não procura.
    Object.assign(No.prototype, { querySelector: () => null, contains: () => false });
    tela = montarComElementos(
      <QueryClientProvider client={clienteSemRede()}>
        <ToastProvider>
          <MemoryRouter>
            <MetadadosDoCorteModal projetoId="p1" corte={corte} status={status} aoFechar={fechou} />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );
    Object.assign(globalThis.document, {
      querySelector: () => null,
      body: {},
      addEventListener: (tipo: string, f: (e: object) => void) => tipo === 'keydown' && teclas.add(f),
      removeEventListener: (_: string, f: (e: object) => void) => teclas.delete(f),
    });
    await assentar();
  }

  afterEach(async () => {
    await tela.limpar();
    teclas.clear();
    fechou.mockReset();
    delete (No.prototype as unknown as Record<string, unknown>).querySelector;
    delete (No.prototype as unknown as Record<string, unknown>).contains;
  });

  const SAIDAS: [string, () => Promise<unknown>][] = [
    ['o X', () => fecharNoX(tela)],
    ['o clique fora', () => tela.disparar(tela.achar((n) => n.props.role === 'presentation')[0], 'onClick')],
    [
      'o Esc',
      async () => {
        teclas.forEach((f) => f({ key: 'Escape', target: null, stopPropagation: nada }));
        await assentar();
      },
    ],
  ];

  describe.each(SAIDAS)('por %s', (_, sair) => {
    it('sem alteração, fecha direto', async () => {
      await abrir();
      await sair();
      expect(perguntou(tela)).toBe(false);
      expect(fechou).toHaveBeenCalledOnce();
    });

    it('com alteração, pergunta; "Continuar editando" mantém e "Descartar" fecha', async () => {
      await abrir();
      await mexerNaInfluencia(tela);
      await sair();
      expect(perguntou(tela)).toBe(true);
      expect(fechou).not.toHaveBeenCalled();

      await tela.disparar(tela.botao('Continuar editando'), 'onClick');
      expect(perguntou(tela)).toBe(false);
      expect(influencia(tela)).toBe('mais tensão');

      await sair();
      await tela.disparar(tela.botao('Descartar'), 'onClick');
      expect(fechou).toHaveBeenCalledOnce();
    });
  });

  it('"Abrir a tela de metadados" também é sair: com alteração, pergunta antes de navegar', async () => {
    await abrir();
    await mexerNaInfluencia(tela);
    await tela.disparar(tela.botao('Abrir a tela de metadados'), 'onClick');
    expect(perguntou(tela)).toBe(true);
  });
});

describe('o Esc de um Dialog aberto dentro da caixa é dele (D-1208)', () => {
  it('o do Radix não põe aria-modal: basta ser um diálogo dentro da caixa', () => {
    const deDentro = {};
    const caixa = { contains: (outro: unknown) => outro === deDentro } as unknown as HTMLElement;
    const alvo = {
      closest: (seletor: string) => (seletor === '[role="dialog"]' ? deDentro : null),
    } as unknown as EventTarget;
    expect(escDeOutroModal(alvo, caixa)).toBe(true);
  });
});
