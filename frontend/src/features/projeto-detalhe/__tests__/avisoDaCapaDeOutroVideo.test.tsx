import type { ReactElement } from 'react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { campo, clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import { PublicarMassaModal } from '../PublicarMassaModal';
import { PublicarTiktokModal } from '../PublicarTiktokModal';

// RN-76: a capa do TikTok tirada de um quadro que saiu do vídeo avisa onde ela sobe, no
// envio de cada corte e no lote, e não trava nenhum dos dois.

vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('../useHorarioSugerido', () => ({ useDataDoAvulso: () => ['', () => {}, () => {}] }));

const NO_LOTE = 'A capa do TikTok do corte #2 é um quadro que não está mais no vídeo';
const NA_LINHA = 'A capa do TikTok é um quadro que não está mais no vídeo';

const corte = (numero: number, fora = false, tiktok_publicado_em = '') =>
  statusExportPendente({
    corte_id: `c${numero}`, numero, titulo: `Corte ${numero}`, video_pronto: true,
    capa_tiktok_fora_do_video: fora, tiktok_publicado_em,
  });

let tela: Tela | undefined;
beforeEach(() => {
  tela = undefined;
});
afterEach(() => tela?.limpar());
const montar = async (elemento: ReactElement) => {
  tela = await montarDialogo(elemento, clienteSemRede((qc) => qc.setQueryData(['shorts', 'lote'], { lote: null })));
  return tela;
};
const tiktok = (...cortes: ReturnType<typeof corte>[]) =>
  montar(<PublicarTiktokModal open onClose={() => undefined} projetoId="p1" cortes={cortes} />);

it('avisa no lote e na linha do corte, e deixa publicar', async () => {
  const aberta = await tiktok(corte(1), corte(2, true));
  expect(aberta.texto()).toContain(NO_LOTE);
  expect(aberta.texto().split(NA_LINHA)).toHaveLength(2);
  expect(aberta.texto()).toContain('Subir todos (2)');
  expect(aberta.texto()).toContain('Publicar com o robô');
});

it('cala quando toda capa é do vídeo de agora', async () => {
  expect((await tiktok(corte(1), corte(2))).texto()).not.toContain('não está mais no vídeo');
});

it('o lote com quantidade avisa só do que vai subir', async () => {
  const aberta = await tiktok(corte(1), corte(2, true));
  await aberta.digitar(campo(aberta, 'quantidade'), '1');
  expect(aberta.texto()).not.toContain(NO_LOTE);
  expect(aberta.texto()).toContain(NA_LINHA);
});

it('o corte que já foi ao TikTok não avisa mais', async () => {
  const aberta = await tiktok(corte(1), corte(2, true, '2026-01-01T00:00:00'));
  expect(aberta.texto()).not.toContain('não está mais no vídeo');
});

it('o envio ao YouTube não fala da capa do TikTok', async () => {
  const aberta = await montar(
    <PublicarMassaModal open onClose={() => undefined} projetoId="p1" cortesProntos={[corte(2, true)]} />,
  );
  expect(aberta.texto()).not.toContain('não está mais no vídeo');
});
