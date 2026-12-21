import type { OverflowMenuItem } from '@/components/ui/overflow-menu';
import { useToast } from '@/components/ui/toaster';
import { useReiniciarLive } from '@/features/projetos/useProjetos';
import { mensagemErro } from '@/lib/mensagemErro';
import type { Projeto } from '@/types/models';

// D-1308 · Reiniciar a live em erro pelo próprio card. O "Reiniciar falhados" da
// Biblioteca só baixa de novo e, por isso, só pega a live sem vídeo: a que falhou
// depois de baixar (na transcrição ou na análise) ficava presa, com o card oferecendo
// só "Ver o que falhou". Quem decide de onde recomeçar é o backend; a tela diz o que
// ele fez ("Recomecei pela transcrição…") ou por que não deu.

/** O item "Reiniciar" do card, só para a live em erro; `null` nas outras. */
export function useItemReiniciar(projeto: Projeto): OverflowMenuItem | null {
  const reiniciar = useReiniciarLive();
  const { notify } = useToast();
  if (projeto.status !== 'erro') return null;
  return {
    icon: 'rotate-ccw',
    label: reiniciar.isPending ? 'Reiniciando…' : 'Reiniciar',
    title: projeto.erro_msg ? `Falhou: ${projeto.erro_msg}` : 'Recomeça da etapa que falhou.',
    disabled: reiniciar.isPending,
    onClick: () =>
      reiniciar.mutate(projeto.id, {
        onSuccess: (r) => notify(r.message, { tone: 'success' }),
        onError: (err) => notify(mensagemErro(err, 'Não deu para reiniciar a live.'), { tone: 'error' }),
      }),
  };
}
