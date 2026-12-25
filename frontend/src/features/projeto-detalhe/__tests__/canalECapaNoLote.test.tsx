import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { dosTipo, elementos, textoDe, type Props } from '@/features/editor/__tests__/telaSemDom';
import { Miniatura } from '@/components/ui/miniatura';
import { Modal } from '@/components/ui/modal';
import { channelsApi } from '@/features/channels/api/canais';
import { publicacaoApi } from '@/features/publicacao/api';
import { settingsApi } from '@/features/settings/api';
import { agendaKey } from '@/features/shorts/useAgendaDoLote';
import type { StatusExportCorte } from '@/types/models';
import { DestinoDoLote } from '../canalDoEnvio';
import { CapaDoEnvio } from '../CapaDoEnvio';
import { PublicarMassaModal } from '../PublicarMassaModal';

// O lote do YouTube é público e sem volta, e a janela não dizia em que canal ele sai nem com que
// capa. As duas respostas vêm de onde o envio as tira: o canal ativo, lido na hora de subir, e a
// capa do pacote de upload antes da dos metadados.

const corte = { corte_id: 'c1', numero: 4, titulo: 'Corte 4', thumbnail_path: 'thumbnails/nova.png' } as StatusExportCorte;
const linha = { alvo_tipo: 'corte', alvo_id: 'c1', plataforma: 'youtube', agendar_para: '2035-01-07T12:00', intensidade: 'forte', motivo: '' };
const contas = {
  a: { destino: 'youtube', rotulo: 'YouTube', conta_id: 'UC-a', nome: 'Conta A', gravada_em: '' },
  b: { destino: 'youtube', rotulo: 'YouTube', conta_id: '', nome: '', gravada_em: '' },
};

let ativo: 'a' | 'b';
let arvore: ReactNode;
let limpar: () => Promise<void>;
let enviar: ReturnType<typeof vi.spyOn>;

async function desenhar(tela: () => ReactNode, cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } })) {
  function Sonda() {
    arvore = tela();
    return null;
  }
  ({ limpar } = montar(<QueryClientProvider client={cliente}><Sonda /></QueryClientProvider>));
  await assentar();
}

beforeEach(() => {
  ativo = 'a';
  vi.spyOn(channelsApi, 'listar').mockImplementation(async () => ({
    ativo,
    canais: [
      { id: 'a', nome: 'Canal A', handle: '@a', ativo: ativo === 'a' },
      { id: 'b', nome: 'Canal B', handle: '@b', ativo: ativo === 'b' },
    ],
  }) as never);
  vi.spyOn(settingsApi, 'listarContasDosDestinos').mockImplementation(async () => [contas[ativo]] as never);
  enviar = vi.spyOn(publicacaoApi, 'bulkYoutube').mockResolvedValue({} as never);
});
afterEach(async () => {
  await limpar();
  vi.restoreAllMocks();
});

describe('o canal de destino na janela do lote', () => {
  const props = { open: true, onClose: () => {}, projetoId: 'p1', cortesProntos: [corte] };
  const cabecalho = () => {
    const modal = dosTipo(arvore, Modal)[0].props as unknown as Parameters<typeof Modal>[0];
    const destino = dosTipo(modal.description, DestinoDoLote)[0].props as unknown as Parameters<typeof DestinoDoLote>[0];
    return textoDe(DestinoDoLote(destino));
  };
  const rodape = () =>
    (dosTipo(arvore, Modal)[0].props.footer as { props: { erro: string | null; onPublicar: () => Promise<void> } }).props;
  let cliente: QueryClient;
  const abrir = () => {
    cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    cliente.setQueryData(agendaKey(['corte:c1'], ['youtube']), { itens: [linha] });
    return desenhar(() => PublicarMassaModal(props), cliente);
  };

  it('diz o canal ativo e a conta do YouTube que o envio aceita', async () => {
    await abrir();
    expect(cabecalho()).toBe('Canal de destino: Canal A (@a) · conta do YouTube: Conta A');
  });

  it('com o outro canal ativo, diz o outro', async () => {
    ativo = 'b';
    await abrir();
    expect(cabecalho()).toBe('Canal de destino: Canal B (@b) · o primeiro envio grava a conta do YouTube conectada');
  });

  it('com o canal mostrado ainda ativo, envia', async () => {
    await abrir();
    await rodape().onPublicar();
    expect(enviar).toHaveBeenCalledTimes(1);
  });

  it('com o canal trocado em outra aba, não envia: mostra o novo e pede para conferir', async () => {
    await abrir();
    ativo = 'b';
    await rodape().onPublicar();
    await assentar();
    expect(enviar).not.toHaveBeenCalled();
    expect(rodape().erro).toContain('O canal ativo agora é Canal B');
    expect(cabecalho()).toContain('Canal B (@b)');

    await rodape().onPublicar();
    expect(enviar).toHaveBeenCalledTimes(1);
  });

  it('se o nome mudou sozinho, por uma releitura de fundo, o primeiro clique ainda não envia', async () => {
    await abrir();
    ativo = 'b';
    await cliente.invalidateQueries({ queryKey: ['canais'] });
    await assentar();
    expect(cabecalho()).toContain('Canal B (@b)');

    await rodape().onPublicar();
    await assentar();
    expect(enviar).not.toHaveBeenCalled();
    expect(rodape().erro).toContain('O canal ativo agora é Canal B');

    await rodape().onPublicar();
    expect(enviar).toHaveBeenCalledTimes(1);
  });

  it('enquanto relê o canal ao abrir, não mostra o que estava guardado', async () => {
    const listar = vi.mocked(channelsApi.listar);
    const guardado = await listar();
    let responder = (_: typeof guardado) => {};
    ativo = 'b';
    const novo = await listar();
    listar.mockImplementation(() => new Promise((resolve) => { responder = resolve; }));
    cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    cliente.setQueryData(['canais'], guardado);
    cliente.setQueryData(agendaKey(['corte:c1'], ['youtube']), { itens: [linha] });
    await desenhar(() => PublicarMassaModal(props), cliente);
    expect(cabecalho()).toBe('Lendo o canal de destino…');

    responder(novo);
    await assentar();
    expect(cabecalho()).toContain('Canal B (@b)');
  });

  it('sem conseguir reler o canal, não envia', async () => {
    await abrir();
    vi.mocked(channelsApi.listar).mockRejectedValue(new Error('sem rede'));
    await rodape().onPublicar();
    await assentar();
    expect(enviar).not.toHaveBeenCalled();
    expect(rodape().erro).toContain('Não consegui confirmar o canal');
  });
});

describe('a capa na janela do lote', () => {
  const capa = () => dosTipo(arvore, Miniatura)[0]?.props as (Props & { src: string; alt: string; onError: () => void }) | undefined;

  it('mostra a do pacote de upload, que é a enviada, com texto alternativo', async () => {
    await desenhar(() => CapaDoEnvio({ projetoId: 'p1', corte }));
    expect(capa()?.src).toMatch(/\/p1\/cortes\/c1\/upload_ready\/thumbnail\.jpg$/);
    expect(capa()?.alt).toBe('Capa do corte 4');
  });

  it('segue a ordem do envio, e sem nenhuma diz "Sem capa" em vez de imagem quebrada', async () => {
    await desenhar(() => CapaDoEnvio({ projetoId: 'p1', corte }));
    const tentadas: string[] = [];
    for (let atual = capa(); atual && tentadas.length < 9; atual = capa()) {
      tentadas.push(atual.src.split('/p1/')[1]);
      atual.onError();
      await assentar();
    }
    expect(tentadas).toEqual([
      'cortes/c1/upload_ready/thumbnail.jpg',
      'cortes/c1/upload_ready/thumbnail.png',
      'cortes/c1/upload_ready/thumbnail.webp',
      'thumbnails/nova.png',
    ]);
    expect(elementos(arvore).some((e) => e.props.children === 'Sem capa')).toBe(true);
  });
});
