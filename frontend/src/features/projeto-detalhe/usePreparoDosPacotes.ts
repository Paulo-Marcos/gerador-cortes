import { useMutation } from '@tanstack/react-query';
import { recusadoSemCapa } from '@/features/shorts/semCapa';
import { shortsApi } from '@/features/shorts/shortsApi';
import type { StatusExportCorte } from '@/types/models';

/**
 * O "Só preparar pacotes" do lote do TikTok. Em série: numa rajada, a chamada que falha
 * não diz qual corte ficou sem pasta. `abrirPasta: false`: no lote ninguém quer dez
 * exploradores. RN-51: o corte sem capa é pulado, como no lote do robô, e não derruba os
 * outros; a mutação devolve os números que ficaram de fora.
 */
export function usePreparoDosPacotes(onPreparado: (corteId: string) => void) {
  return useMutation({
    mutationFn: async ({ cortes, semCapa }: { cortes: StatusExportCorte[]; semCapa: boolean }) => {
      const pulados: number[] = [];
      for (const corte of cortes) {
        try {
          await shortsApi.stagingTiktokHorizontal(corte.corte_id, { abrirPasta: false, semCapa });
          onPreparado(corte.corte_id);
        } catch (erro) {
          if (!recusadoSemCapa(erro)) throw erro;
          pulados.push(corte.numero);
        }
      }
      return pulados;
    },
  });
}

export function recadoDosPulados(numeros: number[]): string {
  const quais = numeros.map((n) => `#${n}`).join(', ');
  return `Sem a capa vertical, ${numeros.length === 1 ? 'ficou' : 'ficaram'} de fora: ${quais}. Gere a capa ou ligue "Publicar sem capa".`;
}
