import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { campo, montarDialogo } from '@/components/ui/__tests__/provaDaGuarda';
import { ToastProvider } from '@/components/ui/toaster';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import { AvisoDoFinalAntigo } from '../AvisoDoFinalAntigo';
import { EnviarAoYoutubeDialog } from '../DialogosDaLinha';
import { PublicarMassaModal } from '../PublicarMassaModal';
import { PublicarTiktokModal } from '../PublicarTiktokModal';

// RN-76: o vídeo pronto de um bruto anterior avisa onde ele sai para o público, sem travar.

vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));

const corte = (numero: number, final_defasado = false) =>
  statusExportPendente({
    corte_id: `c${numero}`, numero, titulo: `Corte ${numero}`, video_pronto: true,
    metadados_completos: true, thumbnail_pronta: true, final_defasado,
  });

const aviso = (...cortes: ReturnType<typeof corte>[]) =>
  renderToStaticMarkup(<AvisoDoFinalAntigo cortes={cortes} />);

const envio = (defasado: boolean) =>
  renderToStaticMarkup(
    <EnviarAoYoutubeDialog
      corte={corte(3, defasado)} canal={undefined} capa={undefined} agendarEm=""
      setAgendarEm={() => undefined} aoFechar={() => undefined} aoEnviar={() => undefined}
    />,
  );

const janela = (tela: ReactElement) =>
  renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>{tela}</ToastProvider>
    </QueryClientProvider>,
  );
const fechar = () => undefined;

describe('RN-76 · aviso do vídeo final antigo', () => {
  it('cala quando todo vídeo é do bruto atual', () => {
    expect(aviso(corte(1), corte(2))).toBe('');
  });

  it('no lote, nomeia só os cortes que levariam os trechos antigos', () => {
    expect(aviso(corte(1), corte(2, true), corte(5, true))).toContain('Os vídeos prontos dos cortes #2, #5 são');
  });

  it('no envio ao YouTube, avisa e deixa enviar', () => {
    const html = envio(true);
    expect(html).toContain('O vídeo pronto do corte #3 é de antes do bruto atual');
    expect(html).toContain('Enviar ao YouTube agora');
    expect(html).not.toContain('disabled=""');
  });

  it('no envio do vídeo atual, não diz nada', () => {
    expect(envio(false)).not.toContain('bruto atual');
  });

  it.each([
    ['YouTube', (c: ReturnType<typeof corte>[]) => <PublicarMassaModal open onClose={fechar} projetoId="p1" cortesProntos={c} />],
    ['TikTok', (c: ReturnType<typeof corte>[]) => <PublicarTiktokModal open onClose={fechar} projetoId="p1" cortes={c} />],
  ])('o lote do %s avisa só quando há vídeo antigo', (_rede, tela) => {
    expect(janela(tela([corte(1), corte(2, true)]))).toContain('O vídeo pronto do corte #2 é de antes do bruto atual');
    expect(janela(tela([corte(1), corte(2)]))).not.toContain('bruto atual');
  });

  it('no lote do TikTok com quantidade, avisa só do que vai subir', async () => {
    const tela = await montarDialogo(
      <PublicarTiktokModal open onClose={fechar} projetoId="p1" cortes={[corte(1), corte(2, true)]} />,
    );
    expect(tela.texto()).toContain('antes do bruto atual');
    await tela.digitar(campo(tela, 'quantidade'), '1');
    expect(tela.texto()).not.toContain('antes do bruto atual');
    await tela.limpar();
  });
});
