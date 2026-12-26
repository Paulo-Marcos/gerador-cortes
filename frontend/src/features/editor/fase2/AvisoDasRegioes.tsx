import type { Corte } from '@/types/models';

type Aviso = NonNullable<Corte['aviso_das_regioes']>;

const regioes = (n: number) => (n === 1 ? '1 região de layout' : `${n} regiões de layout`);

function oQueAconteceu({ sumiram, encolheram }: Aviso): string {
  const partes = [
    sumiram > 0 && `${regioes(sumiram)} ${sumiram === 1 ? 'saiu' : 'saíram'} do vídeo`,
    encolheram > 0 && `${regioes(encolheram)} ${encolheram === 1 ? 'encolheu' : 'encolheram'}`,
  ];
  return partes.filter(Boolean).join(' e ');
}

/**
 * RN-72: o que a troca do bruto fez com as regiões de layout. A região segue o trecho da
 * live; se o trecho saiu do corte, ela sai junto, e sem isto sumiria calada. O aviso some
 * no próximo bruto ou quando o operador mexe nas regiões; o de origem desconhecida, só então.
 */
export function AvisoDasRegioes({ aviso }: { aviso: Corte['aviso_das_regioes'] }) {
  if (!aviso) return null;
  return (
    <div
      role="status"
      className="rounded-ladrilho border border-aviso/40 bg-aviso/10 px-3 py-2 text-pequeno text-fg"
    >
      {aviso.sem_registro && (
        <p>
          <b className="font-bold">Confira as regiões de layout.</b> O bruto anterior é antigo e não diz de que
          trechos saiu. Elas ficaram no mesmo segundo e podem estar em cima de outro trecho.
        </p>
      )}
      {aviso.sumiram + aviso.encolheram > 0 && (
        <p>
          <b className="font-bold">No bruto novo, {oQueAconteceu(aviso)}</b>, porque o trecho marcado foi removido do
          corte. Se o trecho voltar, o layout volta com ele.
        </p>
      )}
    </div>
  );
}
