import { porQueFoge } from './resumoDosPadroes';
import type { ShortSugerido } from './shortsApi';
import { palcoQueVale, usePalcoNaTela } from './leiturasDosPadroes';
import { useGanchoPadrao } from './useShortsDoCorte';

/** Quem não segue os padrões, e por quê. Só há de que fugir onde o corte tem um padrão. */
export function TrechosForaDoPadrao({
  corteId,
  shorts,
  onIrAoTrecho,
}: {
  corteId: string;
  shorts: ShortSugerido[];
  onIrAoTrecho: (shortId: string) => void;
}) {
  const palco = usePalcoNaTela(corteId).palco;
  const gancho = useGanchoPadrao(corteId).data;
  if (!palco || !gancho || shorts.length === 0) return null;

  const padroes = { palco: Boolean(palcoQueVale(palco).id), gancho: Boolean(gancho.nome) };
  if (!padroes.palco && !padroes.gancho) return null;
  const fogem = shorts
    .map((short, indice) => ({ short, numero: indice + 1, motivos: porQueFoge(short, padroes) }))
    .filter(({ motivos }) => motivos.length > 0);

  return (
    <footer className="border-t border-fio pt-1.5 text-micro text-fg-2">
      {fogem.length === 0 ? (
        <p>Todos os trechos seguem os padrões.</p>
      ) : (
        <>
          <p className="font-semibold text-fg">
            {fogem.length} de {shorts.length} {shorts.length === 1 ? 'trecho' : 'trechos'} {fogem.length === 1 ? 'foge' : 'fogem'} do padrão
          </p>
          <ul>
            {fogem.map(({ short, numero, motivos }) => (
              <li key={short.id}>
                <button
                  type="button"
                  title={`Ir ao trecho ${numero}`}
                  onClick={() => onIrAoTrecho(short.id)}
                  className="flex w-full items-baseline gap-1.5 rounded-etiqueta py-0.5 text-left outline-none hover:text-fg focus-visible:ring-2 focus-visible:ring-foco"
                >
                  <span className="font-code text-fg-3">{numero}</span>
                  <span className="max-w-[50%] flex-none truncate">{short.titulo}</span>
                  <span className="min-w-0 text-fg">{motivos.join(', ')}</span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </footer>
  );
}
