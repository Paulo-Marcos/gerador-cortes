// RN-70: onde o público deste vídeo sai e onde fica, ao lado do normal do canal.
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { Modal } from '@/components/ui/modal';
import { Skeleton } from '@/components/ui/skeleton';
import { mensagemErro } from '@/lib/mensagemErro';
import type { CurvaDeRetencao, LeituraDaCurva, MarcaDaCurva, VideoFrenteAoCanal } from './api';
import {
  falarDaAbertura,
  falarDaFalta,
  falarDaQueda,
  falarDeQuemSegura,
  falarDoNormal,
  falarDoTrecho,
} from './curvaDeRetencao';
import { GraficoDaCurva } from './GraficoDaCurva';
import { useCurvaDeRetencao } from './useFrenteAoCanal';

interface Props {
  video: Pick<VideoFrenteAoCanal, 'video_id' | 'titulo'>;
  aoFechar: () => void;
}

export function CurvaDeRetencaoModal({ video, aoFechar }: Props) {
  const curva = useCurvaDeRetencao(video.video_id);
  return (
    <Modal open size="lg" onClose={aoFechar} title="Curva de retenção" description={video.titulo || 'Vídeo sem título'}>
      {curva.data ? (
        <Conteudo curva={curva.data} />
      ) : curva.isError ? (
        <EstadoDeErro
          className="p-6"
          titulo="Não consegui carregar a curva"
          motivo={mensagemErro(curva.error, 'O backend não respondeu. Tente de novo.')}
          aoTentar={() => void curva.refetch()}
        />
      ) : (
        <div role="status">
          <span className="sr-only">Carregando a curva…</span>
          <Skeleton className="h-[320px] w-full" />
        </div>
      )}
    </Modal>
  );
}

function Conteudo({ curva }: { curva: CurvaDeRetencao }) {
  const { leitura } = curva;
  if (!leitura) return <p className="max-w-[70ch] text-corpo text-fg-2">{falarDaFalta(curva)}</p>;
  return (
    <div className="grid gap-4">
      <p className="text-corpo text-fg">{falarDaAbertura(leitura.abertura)}</p>
      <GraficoDaCurva leitura={leitura} duracaoSeg={curva.duracao_seg} />
      <Marcas leitura={leitura} />
      <p className="max-w-[90ch] text-pequeno text-fg-3">
        {falarDoNormal(leitura.normal, curva.tipo)} Tudo nos primeiros 28 dias. Passa de 100% onde houve quem
        voltasse para rever. As marcas dizem onde, não por quê.
      </p>
    </div>
  );
}

function Marcas({ leitura }: { leitura: LeituraDaCurva }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Lista
        titulo="Maiores quedas"
        marcas={leitura.quedas}
        falar={falarDaQueda}
        vazia="Nenhuma queda fora do ritmo do próprio vídeo."
      />
      <Lista
        titulo="Trechos que seguram"
        marcas={leitura.seguram}
        falar={falarDeQuemSegura}
        vazia="Nenhum trecho segurou mais que o resto do vídeo."
      />
    </div>
  );
}

interface ListaProps {
  titulo: string;
  marcas: MarcaDaCurva[];
  falar: (marca: MarcaDaCurva) => string;
  vazia: string;
}

function Lista({ titulo, marcas, falar, vazia }: ListaProps) {
  return (
    <section aria-label={titulo} className="grid content-start gap-1.5">
      <h3 className="text-pequeno text-fg-3">{titulo}</h3>
      {marcas.length === 0 ? (
        <p className="text-corpo text-fg-2">{vazia}</p>
      ) : (
        <ul className="grid gap-1 text-corpo">
          {marcas.map((marca) => (
            <li key={marca.inicio_seg}>
              <span className="num font-semibold text-fg">{falarDoTrecho(marca)}</span>
              <span className="text-fg-2"> · {falar(marca)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
