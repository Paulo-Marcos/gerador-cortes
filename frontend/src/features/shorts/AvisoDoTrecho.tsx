// O que o operador precisa saber deste short antes de usá-lo: o que a troca do bruto deixou
// para ele decidir (RN-73) e o vídeo que saiu sem o palco (D-1347).
import { SeloDaLegenda } from './SeloDaLegenda';
import type { ShortSugerido } from './shortsApi';

type Aviso = ShortSugerido['aviso_do_trecho'];
type Frase = { titulo: string; explicacao: string };
type ComAvisos = Partial<Pick<ShortSugerido, 'aviso_do_trecho' | 'saiu_sem_palco'>>;

/** O título e o que fazer. Avisa e não bloqueia: publicar assim é escolha do operador. */
export function lerAvisoDoTrecho(aviso: Aviso | undefined): Frase[] {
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

const SEM_PALCO: Record<'video' | 'previa', Frase> = {
  video: {
    titulo: 'Este vídeo saiu sem o palco do canal.',
    explicacao: 'O fundo e a moldura falharam na hora do render. Renderize de novo antes de publicar. O botão fica no menu do cartão, na edição dos shorts.',
  },
  previa: {
    titulo: 'Esta prévia saiu sem o palco do canal.',
    explicacao: 'O fundo e a moldura falharam na hora de montar. Refaça a prévia para conferir; o vídeo final tenta de novo.',
  },
};

/** Tudo o que há para avisar deste short, na mesma forma. */
export function lerAvisosDoShort({ aviso_do_trecho, saiu_sem_palco }: ComAvisos): Frase[] {
  return [...lerAvisoDoTrecho(aviso_do_trecho), ...(saiu_sem_palco ? [SEM_PALCO[saiu_sem_palco]] : [])];
}

export function AvisoDoTrecho({ aviso }: { aviso: Aviso | undefined }) {
  return <Avisos avisos={lerAvisoDoTrecho(aviso)} />;
}

export function AvisosDoShort({ short }: { short: ComAvisos }) {
  return <Avisos avisos={lerAvisosDoShort(short)} />;
}

function Avisos({ avisos }: { avisos: Frase[] }) {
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

/** O que se confere no vídeo pronto antes de publicar: o trecho (RN-73), o palco e a legenda (RN-58). */
export function ConferirAntesDePublicar({ short }: { short: { id: string } & ComAvisos }) {
  return (
    <>
      <AvisosDoShort short={short} />
      <SeloDaLegenda shortId={short.id} />
    </>
  );
}
