import { useRef } from 'react';
import type { OverflowMenuItem } from '@/components/ui/overflow-menu';
import { useToast } from '@/components/ui/toaster';
import { useReiniciarFalhados, useReiniciarLive } from '@/features/projetos/useProjetos';
import { mensagemErro } from '@/lib/mensagemErro';
import type { Projeto } from '@/types/models';

// Reiniciar a live em erro: pelo próprio card (D-1308) ou todas pelo "Reiniciar
// falhados" da Biblioteca (D-1313). Quem decide de onde cada uma recomeça é o backend;
// a tela diz o que ele fez ("Recomecei pela transcrição…") ou por que não deu.

/** O "Reiniciar falhados" da Biblioteca: retoma todas e avisa com a frase do backend. */
export function useReiniciarFalhadosComAviso(): () => void {
  const reiniciar = useReiniciarFalhados();
  const { notify } = useToast();
  // Ref, e não `isPending`: o topo da tela guarda o `onClick` de um render antigo.
  const emCurso = useRef(false);
  return () => {
    if (emCurso.current) return;
    emCurso.current = true;
    // O pedido espera o download das legendas: sem isto o clique parece não ter feito nada.
    notify('Reiniciando as lives em erro…', { tone: 'info' });
    reiniciar.mutate(undefined, {
      onSuccess: (r) => notify(r.message, { tone: r.total === 0 ? 'info' : 'success' }),
      onError: (err) => notify(mensagemErro(err, 'Não deu para reiniciar as lives.'), { tone: 'error' }),
      onSettled: () => {
        emCurso.current = false;
      },
    });
  };
}

/** Reinicia uma live e diz, com a frase do backend, de onde ela recomeçou ou por que não deu. */
export function useReiniciarComAviso(projetoId: string) {
  const reiniciar = useReiniciarLive(projetoId);
  const { notify } = useToast();
  return {
    reiniciando: reiniciar.isPending,
    reiniciar: () =>
      reiniciar.mutate(projetoId, {
        onSuccess: (r) => notify(r.message, { tone: 'success' }),
        onError: (err) => notify(mensagemErro(err, 'Não deu para reiniciar a live.'), { tone: 'error' }),
      }),
  };
}

/** O item "Reiniciar" do card, só para a live em erro; `null` nas outras. */
export function useItemReiniciar(projeto: Projeto): OverflowMenuItem | null {
  const { reiniciando, reiniciar } = useReiniciarComAviso(projeto.id);
  if (projeto.status !== 'erro') return null;
  return {
    icon: 'rotate-ccw',
    label: reiniciando ? 'Reiniciando…' : 'Reiniciar',
    title: projeto.erro_msg ? `Falhou: ${projeto.erro_msg}` : 'Recomeça da etapa que falhou.',
    disabled: reiniciando,
    onClick: reiniciar,
  };
}
