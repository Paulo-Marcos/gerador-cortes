import { Button } from '@/components/ui/button';
import type { PassagemComOrigem } from '@/features/editor/api/temas';
import { Icon } from '@/upgrade/Icon';
import { Fala } from '../Fala';
import { OrigemDaPassagem, temposDaPassagem } from '../OrigemDaPassagem';
import { SemVideo } from './SemVideo';

interface PassagensParaEscolherProps {
  passagens: PassagemComOrigem[];
  semVideo: ReadonlySet<string>;
  /** Todas já entraram, ou o tema não guarda mais nenhuma. */
  haNoVideo: boolean;
  onAdicionar: (passagem: PassagemComOrigem) => void;
}

/** O que o tema guarda e ainda não está no vídeo. */
export function PassagensParaEscolher({ passagens, semVideo, haNoVideo, onAdicionar }: PassagensParaEscolherProps) {
  return (
    <section aria-labelledby="titulo-do-tema" className="flex min-w-0 flex-col gap-3">
      <h2 id="titulo-do-tema" className="text-linha text-fg">
        Passagens do tema
      </h2>
      {passagens.length === 0 ? (
        <p className="text-corpo text-fg-3">
          {haNoVideo
            ? 'Todas já estão no vídeo. O que você guardar para este tema aparece aqui.'
            : 'Este tema não tem passagens guardadas.'}
        </p>
      ) : (
        <ul className="flex flex-col gap-3">
          {passagens.map((p) => (
            <li key={p.id} className="flex flex-col gap-2 rounded-cartao border border-fio bg-vidro px-4 py-3">
              <OrigemDaPassagem passagem={p} />
              {semVideo.has(p.id) ? <SemVideo url={p.url_da_live} /> : null}
              <Fala texto={p.fala} />
              {p.anotacao ? <p className="whitespace-pre-wrap break-words text-corpo text-fg">{p.anotacao}</p> : null}
              <Button
                variant="secundario"
                size="pq"
                className="self-start"
                aria-label={`Adicionar ao vídeo ${temposDaPassagem(p)}`}
                onClick={() => onAdicionar(p)}
              >
                <Icon name="plus" size={14} />
                Adicionar ao vídeo
              </Button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
