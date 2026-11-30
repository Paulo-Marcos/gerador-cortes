// D-1208: a saída da caixa de posicionamento, que desenha o próprio `role="dialog"`:
// o Esc, o clique fora e o X pedem confirmação quando há ajuste que o "Aplicar e
// fechar" ainda não levou. Saiu do modal junto com a trava da rolagem da página.
import { useEffect, useRef } from 'react';
import { useSaidaDaCaixa } from '@/components/ui/caixa-guardada';
import { escDeOutroModal } from '@/features/metadata/useFocoDoModal';
import { sharedConfigEquals, type YoutubeBackgroundId, type YoutubePlaca, type YoutubeSharedConfig } from '@/shared/palco/youtubeLayout';

interface Ajustes {
  config: YoutubeSharedConfig;
  fundo: YoutubeBackgroundId;
  placa: YoutubePlaca;
}

/** Os recortes, o fundo e a placa do rascunho diferem dos que abriram a caixa. */
export function posicionamentoMudou(agora: Ajustes, aoAbrir: Ajustes): boolean {
  return (
    !sharedConfigEquals(agora.config, aoAbrir.config) ||
    agora.fundo !== aoAbrir.fundo ||
    JSON.stringify(agora.placa) !== JSON.stringify(aoAbrir.placa)
  );
}

export function useSaidaDoPosicionamento(open: boolean, onClose: () => void, mudou: boolean) {
  const caixa = useRef<HTMLDivElement>(null);
  const saida = useSaidaDaCaixa(onClose, mudou);
  const pedir = useRef(saida.pedir);
  useEffect(() => {
    pedir.current = saida.pedir;
  });

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      // O Esc de um diálogo aberto dentro (o nome do preset, a confirmação) é dele.
      if (e.key === 'Escape' && !escDeOutroModal(e.target, caixa.current)) pedir.current();
    };
    // Na captura: num Esc de verdade o React redesenha entre um ouvinte e outro, e na
    // borbulha o diálogo de dentro já teria saído da tela, com o alvo solto.
    document.addEventListener('keydown', onKey, true);
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey, true);
      document.body.style.overflow = '';
    };
  }, [open]);

  return { caixa, saida };
}
