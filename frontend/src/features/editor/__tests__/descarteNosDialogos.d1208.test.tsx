import { useState } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { campo, clienteSemRede, perguntou, provarDescarte, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { QueryClientProvider } from '@tanstack/react-query';
import { ToastProvider } from '@/components/ui/toaster';
import { DEFAULT_YOUTUBE_LAYOUT } from '@/shared/palco/youtubeLayout';
import { AdicionarCorteModal } from '../AdicionarCorteModal';
import { ReadingModal } from '../CommonTopBar';
import { NomeDoPresetDialog } from '../fase2/NomeDoPresetDialog';
import { PosicionamentoModal } from '../fase2/PosicionamentoModal';

// D-1208: os diálogos do editor com campo. Intocados, fecham direto; mexidos, perguntam.

// Nada de rede: um teste de tela nunca fala com um backend que esteja de pé.
vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/components/ui/tooltip', () => ({ Tooltip: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
// A caixa de posicionamento: as prévias medem o vídeo e não guardam o que se perde.
vi.mock('../fase2/CropPicker', () => ({ CropPicker: () => null }));
vi.mock('../fase2/SlotPreview', () => ({ SlotPreview: () => null }));
vi.mock('../fase2/PreviaQueCabe', () => ({ PreviaQueCabe: () => null }));
vi.mock('../fase2/MenuDoModal', () => ({ MenuDoModal: () => null, gruposDoModal: () => ['telas'] }));
vi.mock('../fase2/BarraDePresets', () => ({ PresetsNaFaixa: () => null }));
vi.mock('../fase2/PaineisDoPalco', () => ({ PainelDoPalco: () => null, AbaixoDaPrevia: () => null }));
vi.mock('@/features/channels/EstiloNoModal', () => ({ EstiloNoModal: () => null }));
vi.mock('../fase2/PainelDasTelas', () => ({
  PainelDasTelas: ({ telas, onTelas }: { telas: number; onTelas: (n: 1 | 2) => void }) => (
    <input name="telas" value={String(telas)} onChange={(e) => onTelas(Number(e.target.value) as 1 | 2)} />
  ),
}));
vi.mock('@/features/channels/usePalcoDoModal', () => ({
  usePalcoDoModal: () => ({
    rascunho: null,
    efetivo: undefined,
    componentes: null,
    estilo: 'atual',
    mudou: false,
    aplicar: () => {},
    paraPreset: () => undefined,
  }),
}));

provarDescarte('adicionar corte', {
  dialogo: (fechar) => <AdicionarCorteModal open onClose={fechar} projetoId="p1" />,
  mexer: (t) => t.digitar(campo(t, 'titulo_proposto'), 'Um título'),
  valor: (t) => campo(t, 'titulo_proposto').props.value,
  mexido: 'Um título',
});

provarDescarte('leitura (autor e parte)', {
  dialogo: (fechar) => <ReadingModal open author="Autora" part={1} onClose={fechar} onSave={() => undefined} />,
  mexer: (t) => t.digitar(campo(t, 'autor_leitura'), 'Outra pessoa'),
  valor: (t) => campo(t, 'autor_leitura').props.value,
  mexido: 'Outra pessoa',
});

function NomeDoPreset({ fechar }: { fechar: () => void }) {
  const [nome, setNome] = useState('Estúdio');
  return (
    <NomeDoPresetDialog
      titulo="Renomear preset"
      descricao="d"
      placeholder="p"
      value={nome}
      onChange={setNome}
      onConfirm={() => undefined}
      onClose={fechar}
      confirmLabel="Renomear"
      confirmIcon="save"
      pending={false}
    />
  );
}

provarDescarte('nome do preset de posicionamento', {
  dialogo: (fechar) => <NomeDoPreset fechar={fechar} />,
  mexer: (t) => t.digitar(campo(t, 'nome'), 'Estúdio menor'),
  valor: (t) => campo(t, 'nome').props.value,
  mexido: 'Estúdio menor',
});

describe('a leitura: o "Cancelar" joga o rascunho fora (D-1208)', () => {
  it('cancelado, o diálogo volta a mostrar o que está gravado', async () => {
    function Tela() {
      return <ReadingModal open author="Autora" part={1} onClose={() => undefined} onSave={() => undefined} />;
    }
    const tela = montarComElementos(<Tela />);
    await assentar();
    await tela.digitar(campo(tela, 'autor_leitura'), 'Rascunho');
    await tela.disparar(tela.botao('Cancelar'), 'onClick');

    expect(campo(tela, 'autor_leitura').props.value).toBe('Autora');
    await tela.limpar();
  });
});

describe('posicionamento: a caixa própria também pergunta (D-1208)', () => {
  let tela: Tela;
  const fechou = vi.fn();
  const teclas = new Set<(e: object) => void>();
  const naCaptura: boolean[] = [];

  async function abrir() {
    const { telas, ...config } = DEFAULT_YOUTUBE_LAYOUT.compartilhada;
    const inicial = { telas, ...config };
    tela = montarComElementos(
      <QueryClientProvider client={clienteSemRede((qc) => qc.setQueryData(['layout-presets', 'posicionamento'], []))}>
        <ToastProvider>
          <PosicionamentoModal
            open
            onClose={fechou}
            mode="compartilhada"
            initialConfig={inicial}
            onSave={() => undefined}
            scopeLabel="Corte"
            videoSrc=""
            currentTime={0}
            fundo={DEFAULT_YOUTUBE_LAYOUT.fundo}
            placa={DEFAULT_YOUTUBE_LAYOUT.placa}
          />
        </ToastProvider>
      </QueryClientProvider>,
    );
    // Antes de os efeitos rodarem: a caixa trava a rolagem do corpo e ouve o teclado.
    Object.assign(globalThis.document, {
      body: { style: {} },
      addEventListener: (tipo: string, f: (e: object) => void, captura?: boolean) => {
        if (tipo !== 'keydown') return;
        teclas.add(f);
        naCaptura.push(captura === true);
      },
      removeEventListener: (_: string, f: (e: object) => void) => teclas.delete(f),
    });
    await assentar();
  }

  afterEach(async () => {
    await tela.limpar();
    teclas.clear();
    naCaptura.length = 0;
    fechou.mockReset();
  });

  const caixa = () => tela.achar((n) => n.props['aria-label'] === 'Posicionamento Compartilhada — Corte')[0];
  /** O DOM de mentira não tem `closest`: o alvo diz de que diálogo é. */
  const teclarEsc = async (dialogoDoAlvo: () => unknown = () => null) => {
    teclas.forEach((f) => f({ key: 'Escape', target: { closest: dialogoDoAlvo } }));
    await assentar();
  };
  const SAIDAS: [string, () => Promise<unknown>][] = [
    ['o X', () => tela.disparar(tela.achar((n) => n.props['aria-label'] === 'Fechar modal')[0], 'onClick')],
    ['o clique fora', () => tela.disparar(caixa(), 'onMouseDown', { target: caixa(), currentTarget: caixa() })],
    ['o Esc', () => teclarEsc()],
  ];
  const mexer = () => tela.digitar(campo(tela, 'telas'), '1');

  describe.each(SAIDAS)('por %s', (_, sair) => {
    it('sem alteração, fecha direto', async () => {
      await abrir();
      await sair();
      expect(perguntou(tela)).toBe(false);
      expect(fechou).toHaveBeenCalledOnce();
    });

    it('com alteração, pergunta; "Continuar editando" mantém e "Descartar" fecha', async () => {
      await abrir();
      await mexer();
      await sair();
      expect(perguntou(tela)).toBe(true);
      expect(fechou).not.toHaveBeenCalled();

      await tela.disparar(tela.botao('Continuar editando'), 'onClick');
      expect(perguntou(tela)).toBe(false);
      expect(campo(tela, 'telas').props.value).toBe('1');

      await sair();
      await tela.disparar(tela.botao('Descartar'), 'onClick');
      expect(fechou).toHaveBeenCalledOnce();
    });
  });

  // Medido no navegador: num Esc de verdade o React redesenha ENTRE um ouvinte e outro. Na
  // borbulha, o Radix já tinha tirado a confirmação da tela quando a caixa olhava o alvo;
  // ele parecia de fora, e a pergunta reabria. Na captura, ela olha antes de todos.
  it('ouve o Esc na captura, antes de o diálogo de dentro sair da tela', async () => {
    await abrir();
    expect(naCaptura).toEqual([true]);
  });

  it('o Esc de um diálogo aberto dentro é dele: a caixa não fecha nem pergunta', async () => {
    await abrir();
    const deDentro = {};
    Object.assign(caixa(), { contains: (outro: unknown) => outro === deDentro });
    await teclarEsc(() => deDentro);
    expect(fechou).not.toHaveBeenCalled();
    expect(perguntou(tela)).toBe(false);
  });
});
