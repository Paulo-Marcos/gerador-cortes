import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it } from 'vitest';
import type { PendenciaDePublicacao } from '@/features/shorts/loteApi';
import { PendenciasNaFila } from '../PendenciasNaFila';

// RN-67: dispensar o envio que pode ter saído também deixa enviar o vídeo de novo, e quem
// clica sem saber disso publica em dobro. O que nem saiu segue com a dica de sempre.

function dicaDe(estado: PendenciaDePublicacao['estado']): string {
  const pendencia = {
    id: 'r1', alvo_id: 's1', alvo_tipo: 'short', lote_id: 'l1', plataforma: 'youtube_shorts',
    plataforma_rotulo: 'YouTube Shorts', rotulo: 'Trecho', estado, detalhe: '', agendado_para: '',
    idade_dias: 0, retomada: false, situacao: 'viva',
  } as PendenciaDePublicacao;
  const html = renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <PendenciasNaFila vivas={[pendencia]} fora={[]} prazoDias={14} falhou={false} vazia={false} tentarDeNovo={() => undefined} />
    </QueryClientProvider>,
  );
  const botao = html.match(/<button[^>]*aria-label="Dispensar[^>]*>/)?.[0] ?? '';
  return botao.match(/title="([^"]*)"/)?.[1] ?? '';
}

it.each(['preparando', 'conferir'] as const)('no envio %s, avisa que dispensar deixa enviar de novo', (estado) => {
  expect(dicaDe(estado)).toMatch(/não saiu no perfil.*enviar de novo/);
});

it.each(['aguardando', 'sua_vez'] as const)('no item %s, a dica segue a mesma', (estado) => {
  expect(dicaDe(estado)).toBe('Tirar da fila. Não apaga nem cancela o post; dá para retomar');
});
