import { QueryClientProvider } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { campo, clienteSemRede, fecharNoX, perguntou, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { assentar, montarComElementos } from '@/components/ui/__tests__/domDeElementos';
import { ToastProvider } from '@/components/ui/toaster';
import { DEFAULT_YOUTUBE_LAYOUT } from '@/shared/palco/youtubeLayout';
import { PosicionamentoModal } from '../fase2/PosicionamentoModal';

// D-1205 (2ª rodada da auditoria): "Descartar" no diálogo do nome do preset descarta o
// nome DE FATO. A caixa de posicionamento continua aberta e guarda o nome: sem limpá-lo,
// o "Salvar como novo" reabria com o nome descartado, e já sem pergunta.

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

describe('o nome do preset descartado não volta (D-1205)', () => {
  let tela: Tela;
  afterEach(async () => {
    await tela.limpar();
  });

  it('"Descartar" fecha só o diálogo do nome, e ele reabre vazio', async () => {
    tela = montarComElementos(
      <QueryClientProvider client={clienteSemRede((qc) => qc.setQueryData(['layout-presets', 'posicionamento'], []))}>
        <ToastProvider>
          <PosicionamentoModal
            open
            onClose={() => undefined}
            mode="compartilhada"
            initialConfig={DEFAULT_YOUTUBE_LAYOUT.compartilhada}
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
    Object.assign(globalThis.document, { body: { style: {} } });
    await assentar();
    const salvarComoNovo = async () => {
      await tela.disparar(tela.botao('Salvar como novo'), 'onClick');
      await assentar();
    };

    await salvarComoNovo();
    await tela.digitar(campo(tela, 'nome'), 'nome descartado');
    await fecharNoX(tela);
    expect(perguntou(tela)).toBe(true);
    await tela.disparar(tela.botao('Descartar'), 'onClick');
    await assentar();
    expect(campo(tela, 'nome')).toBeUndefined();

    await salvarComoNovo();

    expect(campo(tela, 'nome').props.value).toBe('');
  });
});
