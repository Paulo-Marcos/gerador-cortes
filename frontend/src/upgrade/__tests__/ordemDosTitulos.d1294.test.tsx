// D-1294: o leitor de tela navega pelos títulos. Logo abaixo do `h1` da tela vem um `h2`; estes
// blocos entravam com `h3` e faziam a lista de títulos pular um degrau.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import type { Canal } from '@/features/channels/api/canais';
import { ChannelCard } from '@/features/channels/ChannelCard';
import { metadataKey } from '@/features/metadata/useMetadataCard';
import { MetadataCard } from '@/features/metadata/MetadataCard';
import { ComoApareceNoYouTube } from '@/features/metadata/ComoApareceNoYouTube';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { EstadoVazio } from '@/components/ui/estado-vazio';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import type { Corte } from '@/types/models';

const canal: Canal = {
  id: 'meu-canal',
  handle: '@meucanal',
  nome: 'Meu canal',
  credito: '',
  youtube_channel_id: '',
  paleta: { primaria: '#112233', secundaria: '#445566', acento: '#778899' },
  ativo: true,
};

/** O corte que ainda não tem título gerado: a tela de Metadados só oferece gerar. */
function MetadadosPorGerar() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  qc.setQueryData(metadataKey('c1'), { id: 'm1', corte_id: 'c1', titulo_youtube: '' });
  return (
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <TooltipProvider>
          <MetadataCard projetoId="p1" cut={{ id: 'c1', numero: 1 } as unknown as Corte} variant="tela" />
        </TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>
  );
}

const niveis = (html: string) => [...html.matchAll(/<h([1-6])\b/g)].map((m) => Number(m[1]));

describe('o bloco que vem direto sob o título da tela', () => {
  it.each([
    ['estado vazio', <EstadoVazio titulo="Nada na fila" />],
    ['estado de erro', <EstadoDeErro titulo="Não consegui consultar a fila" />],
    ['prévia do YouTube', <ComoApareceNoYouTube titulo="O juro sobe" />],
    ['metadados por gerar', <MetadadosPorGerar />],
    ['cartão do canal', <ChannelCard canal={canal} selecionando={false} onSelecionar={() => {}} onEditar={() => {}} />],
  ])('%s começa no nível 2', (_nome, bloco) => {
    expect(niveis(renderToStaticMarkup(bloco))[0]).toBe(2);
  });
});
