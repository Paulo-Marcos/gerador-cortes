import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useState } from 'react';
import type { Mock } from 'vitest';
import type { Corte } from '@/types/models';
import { useSincronia } from '@/upgrade/useSincronia';
import { PendenciasDoCorte } from '../PendenciasDoCorte';
import { assentar, montar } from './domMinimo';

// D-1235 · As pendências do corte junto do aviso de sincronia do trilho, como no app.
//
// As pendências criam consultas no render (a conferência leva a versão do corte na chave;
// um corte novo traz chaves novas), e criar consulta avisa o cache na hora. Se o mesmo
// render já desenhou o aviso com um estado novo (uma busca começou no mesmo gesto), o
// React ainda não guardou esse estado: ao ser avisado, acha que mudou e manda redesenhar o
// aviso no meio do render das pendências. O `flushSync` dos testes junta as duas
// atualizações num render só, como faz um clique.
//
// O React só acusa uma vez por componente em cada módulo: cada caso mora no próprio arquivo.

export interface Apis {
  corte: Mock;
  conferir: Mock;
  bruto: Mock;
}

// Sem nada em aberto as pendências não desenham (`null`), e o domMinimo basta.
export const corteDe = (id: string) =>
  ({ id, alertas_conferir: [], cenas_remotion: [], cenas_validadas: 1, youtube_video_id: '' }) as unknown as Corte;

/** O que o AvisoDeSincroniaDoApp faz, sem desenhar: lê a sincronia do app. */
function AvisoDoTrilho() {
  useSincronia();
  return null;
}

export const barra = { trocar: (_id: string): void => undefined, redesenhar: (): void => undefined };

/** A barra do editor: desenha as pendências do corte aberto. */
function Barra() {
  const [id, setId] = useState('c1');
  const [, setVolta] = useState(0);
  barra.trocar = setId;
  barra.redesenhar = () => setVolta((n) => n + 1);
  return <PendenciasDoCorte corte={corteDe(id)} />;
}

/** Monta o trilho antes do conteúdo, como a casca; devolve o cliente e quem limpa. */
export async function abrirComOTrilho(apis: Apis) {
  apis.corte.mockImplementation(async (id: string) => corteDe(id));
  apis.conferir.mockResolvedValue({ avisos: [] });
  apis.bruto.mockResolvedValue({ status: 'pronto', bruto_defasado: false });
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const { limpar } = montar(
    <QueryClientProvider client={qc}>
      <AvisoDoTrilho />
      <Barra />
    </QueryClientProvider>,
  );
  await assentar();
  return { qc, limpar };
}

/** Uma busca que fica em voo: o trilho passa a "atualizando". */
export const comecarUmaBusca = (qc: QueryClient) =>
  void qc.prefetchQuery({ queryKey: ['outra-tela'], queryFn: () => new Promise(() => undefined) });

/** Os avisos do React de "atualizou outro componente durante o render". */
export const atualizacoesNoRender = (erro: { mock: { calls: unknown[][] } }) =>
  erro.mock.calls.filter((args) => String(args[0]).includes('while rendering a different component'));
