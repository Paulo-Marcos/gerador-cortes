// RN-73: o que a troca do bruto deixou para o operador decidir neste short.
import { SeloDaLegenda } from './SeloDaLegenda';
import type { ShortSugerido } from './shortsApi';

type Aviso = ShortSugerido['aviso_do_trecho'];

/** O título e o que fazer. Avisa e não bloqueia: publicar assim é escolha do operador. */
export function lerAvisoDoTrecho(aviso: Aviso | undefined): { titulo: string; explicacao: string }[] {
  if (!aviso) return [];
  const avisos = [];
  if (aviso.video_tem_removido) {
    avisos.push({
      titulo: 'Este vídeo ainda mostra um trecho que saiu do corte.',
      explicacao: aviso.fora_do_corte
        ? 'O trecho inteiro foi removido. Confira se ele ainda pode ir ao ar.'
        : 'Se ele saiu por erro ou direito autoral, renderize o short de novo antes de publicar.',
    });
  } else if (aviso.fora_do_corte) {
    avisos.push({
      titulo: 'O trecho deste short saiu do corte.',
      explicacao: 'Devolva o trecho ao corte ou marque outro na régua.',
    });
  }
  if (aviso.sem_registro) {
    avisos.push({
      titulo: 'Confira o trecho deste short.',
      explicacao:
        'O bruto anterior é antigo e não diz de que trechos saiu. O short ficou no mesmo segundo e pode estar em cima de outra fala.',
    });
  }
  if (aviso.video_sem_registro) {
    avisos.push({
      titulo: 'Confira este vídeo antes de publicar.',
      explicacao:
        'Ele saiu de um bruto antigo, que não diz de que trechos foi feito: não dá para saber se mostra algo que saiu do corte.' +
        (aviso.fora_do_corte ? '' : ' Renderizar de novo resolve.'),
    });
  }
  if (aviso.previa_tem_removido) {
    avisos.push({
      titulo: 'Esta prévia ainda mostra um trecho que saiu do corte.',
      explicacao: aviso.fora_do_corte ? 'Ela é de antes da mudança.' : 'O vídeo final sairá sem ele. Refaça a prévia para conferir.',
    });
  }
  if (aviso.capa_fora_do_video) {
    avisos.push({
      titulo: 'A capa é um quadro que não está mais no vídeo.',
      explicacao: 'Ela é de um trecho que saiu do short. Escolha outro quadro antes de publicar.',
    });
  }
  return avisos;
}

export function AvisoDoTrecho({ aviso }: { aviso: Aviso | undefined }) {
  const avisos = lerAvisoDoTrecho(aviso);
  if (avisos.length === 0) return null;
  return (
    <div role="status" className="space-y-1 rounded-ladrilho border border-aviso/40 bg-aviso/10 px-3 py-2 text-pequeno text-fg">
      {avisos.map(({ titulo, explicacao }) => (
        <p key={titulo}>
          <b className="font-bold">{titulo}</b> {explicacao}
        </p>
      ))}
    </div>
  );
}

/** O que se confere no vídeo pronto antes de publicar: o trecho (RN-73) e a legenda (RN-58). */
export function ConferirAntesDePublicar({ short }: { short: { id: string; aviso_do_trecho?: Aviso } }) {
  return (
    <>
      <AvisoDoTrecho aviso={short.aviso_do_trecho} />
      <SeloDaLegenda shortId={short.id} />
    </>
  );
}
