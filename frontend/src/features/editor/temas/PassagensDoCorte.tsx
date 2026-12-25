import { IconButton } from '@/components/ui/icon-button';
import { Icon } from '@/upgrade/Icon';
import type { PassagemGuardada } from '../api/temas';
import { segParaHms } from '../timeUtils';

interface PassagensDoCorteProps {
  passagens: PassagemGuardada[];
  /** O id da que está saindo: o botão dela espera a resposta. */
  tirando?: string;
  onTirar: (passagemId: string) => void;
}

/** O que já foi guardado deste pedaço da live, com o tema, a fala e a volta atrás (RN-60). */
export function PassagensDoCorte({ passagens, tirando, onTirar }: PassagensDoCorteProps) {
  if (passagens.length === 0) {
    return <p className="text-pequeno text-fg-3">Nada guardado deste corte ainda.</p>;
  }
  return (
    <ul className="flex flex-col gap-2">
      {passagens.map((p) => {
        const tempos = `${segParaHms(p.inicio_seg)} → ${segParaHms(p.fim_seg)}`;
        return (
          <li key={p.id} className="flex items-start gap-2 rounded-campo border border-fio bg-poco px-3 py-2">
            <div className="min-w-0 flex-1">
              <p className="break-words text-pequeno font-semibold text-fg">{p.tema}</p>
              <p className="font-mono text-micro tabular-nums text-fg-3">{tempos}</p>
              {p.anotacao ? <p className="mt-1 whitespace-pre-wrap break-words text-pequeno text-fg-2">{p.anotacao}</p> : null}
              <p className="mt-1 line-clamp-2 text-micro text-fg-3">
                {p.fala ? `“${p.fala}”` : 'Sem fala transcrita neste intervalo.'}
              </p>
            </div>
            <IconButton
              variant="fantasma"
              size="pq"
              aria-label={`Tirar ${tempos} de “${p.tema}”`}
              title="Tirar do tema"
              disabled={tirando === p.id}
              onClick={() => onTirar(p.id)}
            >
              <Icon name="undo-2" />
            </IconButton>
          </li>
        );
      })}
    </ul>
  );
}
