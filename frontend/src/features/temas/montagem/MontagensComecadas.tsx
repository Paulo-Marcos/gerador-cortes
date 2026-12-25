import { Link } from 'react-router-dom';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { Icon } from '@/upgrade/Icon';
import type { MontagemComecada } from './montagensApi';

export const rotaDaMontagem = (temaId: string) => `/temas/${temaId}/montagem`;

/** Os vídeos começados. Também é o caminho para o tema que já não tem passagem guardada. */
export function MontagensComecadas({ montagens }: { montagens: MontagemComecada[] }) {
  if (montagens.length === 0) return null;
  return (
    <section aria-labelledby="titulo-das-montagens" className="flex flex-wrap items-center gap-x-5 gap-y-1">
      <h2 id="titulo-das-montagens" className="text-pequeno font-semibold text-fg-2">
        Vídeos em montagem
      </h2>
      {montagens.map((m) => (
        <LinkDeAcao key={m.tema_id} asChild>
          <Link to={rotaDaMontagem(m.tema_id)}>
            <Icon name="film" size={14} />
            {m.tema} · {m.passagem_ids.length === 1 ? '1 passagem' : `${m.passagem_ids.length} passagens`}
          </Link>
        </LinkDeAcao>
      ))}
    </section>
  );
}
