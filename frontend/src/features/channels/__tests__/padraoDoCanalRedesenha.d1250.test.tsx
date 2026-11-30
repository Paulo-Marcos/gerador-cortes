import { useState } from 'react';
import { QueryClientProvider } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { campo, clienteSemRede, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { ToastProvider } from '@/components/ui/toaster';
import { DEFAULT_YOUTUBE_LAYOUT } from '@/shared/palco/youtubeLayout';
import type { AppSettings } from '@/types/models';
import { PadraoDoHorizontalNoCanal } from '../PadraoDoCanalModais';

// D-1250: o padrão do horizontal no canal monta `initialConfig`, `fundo` e `placa` de
// novo a cada desenho. A caixa de posicionamento ressincronizava o rascunho sempre que
// esses objetos mudavam de identidade, então qualquer redesenho de quem a contém
// devolvia a edição ao começo e fechava o diálogo do nome do preset no meio da digitação.

// Nada de rede: um teste de tela nunca fala com um backend que esteja de pé.
vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/components/ui/tooltip', () => ({ Tooltip: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
// As prévias medem o vídeo e não guardam nada do rascunho.
vi.mock('@/features/editor/fase2/CropPicker', () => ({ CropPicker: () => null }));
vi.mock('@/features/editor/fase2/SlotPreview', () => ({ SlotPreview: () => null }));
vi.mock('@/features/editor/fase2/PreviaQueCabe', () => ({ PreviaQueCabe: () => null }));
vi.mock('@/features/editor/fase2/MenuDoModal', () => ({ MenuDoModal: () => null, gruposDoModal: () => ['telas'] }));
vi.mock('@/features/editor/fase2/BarraDePresets', () => ({ PresetsNaFaixa: () => null }));
vi.mock('@/features/editor/fase2/PaineisDoPalco', () => ({ PainelDoPalco: () => null, AbaixoDaPrevia: () => null }));
vi.mock('@/features/channels/EstiloNoModal', () => ({ EstiloNoModal: () => null }));
vi.mock('@/features/editor/fase2/PainelDasTelas', () => ({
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

/** Quem contém o modal na tela de Canais: redesenha quando quiser, sem mudar nada. */
function Pai() {
  const [, setVezes] = useState(0);
  return (
    <>
      <button type="button" onClick={() => setVezes((n) => n + 1)}>
        redesenhar
      </button>
      <PadraoDoHorizontalNoCanal onClose={() => undefined} />
    </>
  );
}

function montar(layoutGlobal: string | null) {
  const settings = { youtube_layout_padrao_global: layoutGlobal } as AppSettings;
  const qc = clienteSemRede((c) => {
    c.setQueryData(['app-settings'], settings);
    c.setQueryData(['layout-presets', 'posicionamento'], []);
    c.setQueryData(['layout-presets', 'posicionamento_full'], []);
  });
  const tela = montarComElementos(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <Pai />
      </ToastProvider>
    </QueryClientProvider>,
  );
  Object.assign(globalThis.document, { body: { style: {} } });
  return tela;
}

describe('o padrão do horizontal no canal aguenta o redesenho do pai (D-1250)', () => {
  let tela: Tela;
  afterEach(async () => {
    await tela.limpar();
  });

  it.each([
    ['sem nada salvo (Full, o padrão do app)', null],
    ['com o Compartilhado salvo no Global', JSON.stringify({ ...DEFAULT_YOUTUBE_LAYOUT, modo_padrao: 'compartilhada' })],
  ])('%s: a edição e o diálogo do nome continuam', async (_caso, layoutGlobal) => {
    tela = montar(layoutGlobal);
    await assentar();
    const telasAntes = campo(tela, 'telas').props.value;
    const outraContagem = telasAntes === '1' ? '2' : '1';

    await tela.digitar(campo(tela, 'telas'), outraContagem);
    await tela.disparar(tela.botao('Salvar como novo'), 'onClick');
    await tela.digitar(campo(tela, 'nome'), 'meu preset');

    await tela.disparar(tela.botao('redesenhar'), 'onClick');

    expect(campo(tela, 'telas').props.value).toBe(outraContagem);
    expect(campo(tela, 'nome')?.props.value).toBe('meu preset');
  });
});
