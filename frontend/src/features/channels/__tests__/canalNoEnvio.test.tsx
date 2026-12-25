import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { textoDe } from '@/features/editor/__tests__/telaSemDom';
import { useUploadYouTube } from '@/features/projeto-detalhe/useProjetoDetalhe';
import { publicacaoApi } from '@/features/publicacao/api';
import { loteApi } from '@/features/shorts/loteApi';
import { shortsApi } from '@/features/shorts/shortsApi';
import { useCriarLote, usePublicarEAtualizar } from '@/features/shorts/useLotePublicacao';
import { channelsApi } from '../api/canais';
import { CanalDeDestino } from '../CanalDeDestino';
import { motivoParaNaoEnviar, useCanalVisto, type DestinoVisto } from '../canalVisto';

// RN-31: o envio lê o login do canal ativo na hora de subir. O corte individual, o short avulso e
// o lote de shorts fazem a conferência que a janela do lote do YouTube já fazia.

type Ativo = 'a' | 'b' | null;
let ativo: Ativo;
let cliente: QueryClient;
let limpar: () => Promise<void>;
let destino: DestinoVisto;
let enviar: () => Promise<unknown>;
let avulso: ReturnType<typeof usePublicarEAtualizar>;

const lista = (id: Ativo) =>
  ({ ativo: id ?? '', canais: ['a', 'b'].map((c) => ({ id: c, nome: `Canal ${c.toUpperCase()}`, handle: `@${c}`, ativo: c === id })) }) as never;

beforeEach(() => {
  ativo = 'a';
  vi.spyOn(channelsApi, 'listar').mockImplementation(async () => lista(ativo));
});
afterEach(async () => {
  await limpar?.();
  vi.restoreAllMocks();
});

const OPCOES = {} as Parameters<typeof loteApi.criar>[2];
const PORTAS: [string, () => ReturnType<typeof vi.spyOn>, () => () => Promise<unknown>][] = [
  ['o corte individual', () => vi.spyOn(publicacaoApi, 'uploadYouTube').mockResolvedValue({} as never), () => {
    const { mutateAsync } = useUploadYouTube();
    return () => mutateAsync({ corteId: 'c1', body: {} as never, canal: destino.canal ?? undefined });
  }],
  ['o short avulso', () => vi.spyOn(shortsApi, 'publicar').mockResolvedValue({} as never), () => {
    // O painel lê a recusa do estado: aqui ela vira a promessa que as outras duas devolvem.
    avulso = usePublicarEAtualizar('c1', destino);
    return async () => {
      avulso.mutate({ shortId: 's1', plataforma: 'youtube_shorts' });
      await assentar();
      if (avulso.error) throw avulso.error;
    };
  }],
  ['o lote de shorts', () => vi.spyOn(loteApi, 'criar').mockResolvedValue({} as never), () => {
    const { mutateAsync } = useCriarLote();
    return () => mutateAsync({ alvos: ['short:s1'], plataformas: ['youtube_shorts'], opcoes: OPCOES, destino });
  }],
];

describe.each(PORTAS)('%s', (_nome, espiar, usarEnvio) => {
  let api: ReturnType<typeof vi.spyOn>;
  let aberto: boolean;
  const abrir = async () => {
    aberto = true;
    cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    function Sonda(): ReactNode {
      destino = useCanalVisto(aberto);
      enviar = usarEnvio();
      return null;
    }
    ({ limpar } = montar(<QueryClientProvider client={cliente}><Sonda /></QueryClientProvider>));
    await assentar();
  };
  beforeEach(() => {
    api = espiar();
  });

  it('com o canal mostrado ainda ativo, envia', async () => {
    await abrir();
    expect(destino.canal?.id).toBe('a');
    await enviar();
    expect(api).toHaveBeenCalledTimes(1);
  });

  it('com o canal trocado, não envia e diz qual está ativo', async () => {
    await abrir();
    ativo = 'b';
    await expect(enviar()).rejects.toThrow('O canal ativo agora é Canal B');
    expect(api).not.toHaveBeenCalled();
  });

  it('uma releitura de fundo não troca o canal à vista, e o clique ainda não envia', async () => {
    await abrir();
    ativo = 'b';
    await cliente.invalidateQueries({ queryKey: ['canais'] });
    await assentar();
    expect(destino.canal?.id).toBe('a');
    await expect(enviar()).rejects.toThrow('Canal B');
    expect(api).not.toHaveBeenCalled();
  });

  it('sem canal ativo, não envia e diz por quê', async () => {
    ativo = null;
    await abrir();
    await expect(enviar()).rejects.toThrow('Nenhum canal ativo');
    expect(api).not.toHaveBeenCalled();
  });

  it('sem conseguir reler o canal, não envia', async () => {
    await abrir();
    vi.mocked(channelsApi.listar).mockRejectedValue(new Error('sem rede'));
    await expect(enviar()).rejects.toThrow('Não consegui confirmar o canal');
    expect(api).not.toHaveBeenCalled();
  });
});

describe.each(PORTAS.slice(1))('%s, depois da recusa', (_nome, espiar, usarEnvio) => {
  it('mostra o canal novo, e o segundo clique envia nele', async () => {
    const api = espiar();
    cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    function Sonda(): ReactNode {
      destino = useCanalVisto(true);
      enviar = usarEnvio();
      return null;
    }
    ({ limpar } = montar(<QueryClientProvider client={cliente}><Sonda /></QueryClientProvider>));
    await assentar();
    ativo = 'b';
    await enviar().catch(() => undefined);
    await assentar();
    expect(destino.canal?.id).toBe('b');
    await enviar();
    expect(api).toHaveBeenCalledTimes(1);
  });
});

describe('o que a janela diz', () => {
  it('nenhum canal nos dois lados também recusa', () => {
    expect(motivoParaNaoEnviar(null, null)).toContain('Nenhum canal ativo');
    expect(motivoParaNaoEnviar(undefined, undefined)).toContain('Nenhum canal ativo');
  });

  it('nomeia o canal, a falta dele e a espera', () => {
    expect(textoDe(CanalDeDestino({ canal: { id: 'a', nome: 'Canal A', handle: '@a' } }))).toContain('Canal A');
    expect(textoDe(CanalDeDestino({ canal: null }))).toBe('Nenhum canal ativo.');
    expect(textoDe(CanalDeDestino({ canal: undefined }))).toContain('Lendo');
  });
});
