import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act } from 'react';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { dosTipo, type Props } from '@/features/editor/__tests__/telaSemDom';
import { Miniatura } from '@/components/ui/miniatura';
import { Modal } from '@/components/ui/modal';
import { channelsApi } from '@/features/channels/api/canais';
import { publicacaoApi } from '@/features/publicacao/api';
import { settingsApi } from '@/features/settings/api';
import { agendaKey } from '@/features/shorts/useAgendaDoLote';
import { exportStatusKey } from '@/shared/chavesDeCache';
import type { StatusExportCorte } from '@/types/models';
import { CapaDoEnvio } from '../CapaDoEnvio';
import { PublicarMassaModal } from '../PublicarMassaModal';

const corte = { corte_id: 'c1', numero: 4, titulo: 'Corte 4', thumbnail_path: null, video_pronto: true } as StatusExportCorte;
const linha = { alvo_tipo: 'corte', alvo_id: 'c1', plataforma: 'youtube', agendar_para: '2035-01-07T12:00', intensidade: 'forte', motivo: '' };

let arvore: ReactNode;
let cliente: QueryClient;
let limpar: () => Promise<void>;

async function desenhar(tela: () => ReactNode) {
  function Sonda() {
    arvore = tela();
    return null;
  }
  ({ limpar } = montar(<QueryClientProvider client={cliente}><Sonda /></QueryClientProvider>));
  await assentar();
}
beforeEach(() => {
  cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});
afterEach(async () => {
  await limpar();
  vi.restoreAllMocks();
});

it('sem canal ativo, a janela do lote não envia e diz por quê', async () => {
  vi.spyOn(channelsApi, 'listar').mockResolvedValue({ ativo: '', canais: [{ id: 'a', nome: 'Canal A', handle: '@a', ativo: false }] } as never);
  vi.spyOn(settingsApi, 'listarContasDosDestinos').mockResolvedValue([]);
  const enviar = vi.spyOn(publicacaoApi, 'bulkYoutube').mockResolvedValue({} as never);
  cliente.setQueryData(agendaKey(['corte:c1'], ['youtube']), { itens: [linha] });
  await desenhar(() => PublicarMassaModal({ open: true, onClose: () => {}, projetoId: 'p1', cortesProntos: [corte] }));
  const rodape = () => (dosTipo(arvore, Modal)[0].props.footer as { props: { erro: string | null; onPublicar: () => Promise<void> } }).props;

  await rodape().onPublicar();
  await assentar();
  expect(enviar).not.toHaveBeenCalled();
  expect(rodape().erro).toContain('Nenhum canal ativo');
});

describe('a capa que fica pronta com a janela aberta', () => {
  const capa = () => dosTipo(arvore, Miniatura)[0]?.props as (Props & { src: string; onError: () => void }) | undefined;
  const esgotar = async () => {
    for (let n = 0; capa() && n < 9; n++) {
      capa()!.onError();
      await assentar();
    }
  };
  let relidoEm = 1;
  const reler = async (novo: Partial<StatusExportCorte>) => {
    atual = { ...atual, ...novo };
    act(() => void cliente.setQueryData(exportStatusKey('p1'), { cortes: [atual] }, { updatedAt: ++relidoEm }));
    await assentar();
  };
  let atual: StatusExportCorte;
  const abrir = async (campos: Partial<StatusExportCorte> = {}) => {
    atual = { ...corte, ...campos };
    await desenhar(() => CapaDoEnvio({ projetoId: 'p1', corte: atual }));
  };

  it('aparece quando o corte ganha capa, sem reabrir', async () => {
    await abrir();
    await esgotar();
    expect(capa()).toBeUndefined();
    await reler({ thumbnail_path: 'thumbnails/nova.png' });
    expect(capa()?.src).toContain('upload_ready/thumbnail.jpg');
  });

  it('com o caminho de antes e o arquivo chegando depois, tenta de novo a cada releitura', async () => {
    await abrir({ thumbnail_path: 'thumbnails/nova.png' });
    await esgotar();
    expect(capa()).toBeUndefined();
    await reler({});
    expect(capa()?.src).toContain('upload_ready/thumbnail.jpg');
  });

  it('sem capa nenhuma, a releitura não fica piscando a tela', async () => {
    await abrir();
    await esgotar();
    await reler({});
    expect(capa()).toBeUndefined();
  });

  it('com uma capa à vista, a releitura não volta ao começo', async () => {
    await abrir({ thumbnail_path: 'thumbnails/nova.png' });
    for (let n = 0; n < 3; n++) {
      capa()!.onError();
      await assentar();
    }
    expect(capa()?.src).toContain('thumbnails/nova.png');
    await reler({});
    expect(capa()?.src).toContain('thumbnails/nova.png');
  });
});
