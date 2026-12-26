// RN-68: cada vídeo com o próprio número, o normal do canal na época dele e a diferença.
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { Segmented } from '@/components/ui/segmented';
import { Skeleton } from '@/components/ui/skeleton';
import {
  Tabela,
  TabelaCabeca,
  TabelaCelula,
  TabelaCorpo,
  TabelaLinha,
  TabelaTitulo,
} from '@/components/ui/tabela';
import { mensagemErro } from '@/lib/mensagemErro';
import { formatarNumero, formatarSeg } from './analisesFormat';
import type { ComparacaoComOCanal, FrenteAoCanal, TipoDeVideo, VideoFrenteAoCanal } from './api';
import { CurvaDeRetencaoModal } from './CurvaDeRetencaoModal';
import {
  diaMesAno,
  falarDaBase,
  falarDaDiferenca,
  falarDaEspera,
  falarDoAndamento,
  falarDoPalpite,
  falarDosNovos,
  porcento,
} from './frenteAoCanal';
import { useYoutubeStatsStatus } from './useAnalises';
import { useFrenteAoCanal, VIDEOS_POR_PAGINA } from './useFrenteAoCanal';

const TITULO = 'Cada vídeo frente ao canal';
const TIPOS = [
  { valor: 'corte', rotulo: 'Cortes' },
  { valor: 'short', rotulo: 'Shorts' },
] as const satisfies readonly { valor: TipoDeVideo; rotulo: string }[];

export function FrenteAoCanalSecao() {
  const [tipo, setTipo] = useState<TipoDeVideo>('corte');
  const [pagina, setPagina] = useState(0);
  const status = useYoutubeStatsStatus();
  const lista = useFrenteAoCanal(tipo, pagina);

  // Sem nenhuma sincronização, a aba já diz o que fazer.
  if (status.data?.total === 0) return null;

  const trocarTipo = (novo: TipoDeVideo) => {
    setTipo(novo);
    setPagina(0);
  };

  return (
    <section aria-label={TITULO} className="grid gap-2.5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-linha text-fg">{TITULO}</h2>
        <Segmented aria-label="Tipo de vídeo" value={tipo} onValueChange={trocarTipo} opcoes={TIPOS} />
      </div>
      <p className="max-w-[90ch] text-pequeno text-fg-3">
        Todos medidos nos primeiros 28 dias. O normal é o vídeo do meio entre os publicados nos 90 dias antes
        de cada um (com poucos, os 20 anteriores); na retenção dos cortes, só os de duração parecida. A
        diferença não diz a causa.
      </p>
      {lista.data ? (
        <Lista dados={lista.data} tipo={tipo} pagina={pagina} aoTrocarPagina={setPagina} />
      ) : lista.isError ? (
        <EstadoDeErro
          className="p-6"
          titulo="Não consegui carregar a comparação com o canal"
          motivo={mensagemErro(lista.error, 'O backend não respondeu. Tente de novo.')}
          aoTentar={() => void lista.refetch()}
        />
      ) : (
        <div role="status">
          <span className="sr-only">Carregando a comparação com o canal…</span>
          <Skeleton className="h-[120px] w-full" />
        </div>
      )}
    </section>
  );
}

interface ListaProps {
  dados: FrenteAoCanal;
  tipo: TipoDeVideo;
  pagina: number;
  aoTrocarPagina: (pagina: number) => void;
}

function Lista({ dados, tipo, pagina, aoTrocarPagina }: ListaProps) {
  const [aberto, setAberto] = useState<VideoFrenteAoCanal | null>(null);
  const novos = falarDosNovos(dados);
  if (dados.total === 0) {
    return (
      <p className="text-corpo text-fg-2">{novos ?? `Nenhum ${tipo} no ar na última sincronização.`}</p>
    );
  }
  const paginas = Math.ceil(dados.total / VIDEOS_POR_PAGINA);
  return (
    <>
      <p className="text-corpo text-fg-2">
        {falarDoAndamento(dados)} {novos}
      </p>
      <div className="overflow-x-auto rounded-cartao border border-fio bg-vidro">
        <Tabela className="min-w-[640px]">
          <TabelaCabeca>
            <TabelaLinha>
              <TabelaTitulo>Vídeo</TabelaTitulo>
              <TabelaTitulo title="A contagem que o YouTube não mudou em agosto de 2026; nos vídeos novos, é menor que a de views do Studio.">
                Views engajadas
              </TabelaTitulo>
              <TabelaTitulo>Retenção</TabelaTitulo>
              <TabelaTitulo>
                <span className="sr-only">Curva</span>
              </TabelaTitulo>
            </TabelaLinha>
          </TabelaCabeca>
          <TabelaCorpo>
            {dados.videos.map((video) => (
              <Linha
                key={video.video_id}
                video={video}
                parecidos={tipo === 'corte' ? 'de duração parecida' : ''}
                aoVerCurva={() => setAberto(video)}
              />
            ))}
          </TabelaCorpo>
        </Tabela>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 text-pequeno text-fg-3">
        <span>{falarDoPalpite(dados)}</span>
        {paginas > 1 && (
          <nav aria-label="Páginas da comparação" className="flex items-center gap-2.5">
            <Button type="button" variant="secundario" disabled={pagina === 0} onClick={() => aoTrocarPagina(pagina - 1)}>
              Mais novos
            </Button>
            <span>
              {pagina + 1} de {paginas}
            </span>
            <Button type="button" variant="secundario" disabled={pagina + 1 >= paginas} onClick={() => aoTrocarPagina(pagina + 1)}>
              Mais antigos
            </Button>
          </nav>
        )}
      </div>
      {aberto && <CurvaDeRetencaoModal video={aberto} aoFechar={() => setAberto(null)} />}
    </>
  );
}

interface LinhaProps {
  video: VideoFrenteAoCanal;
  /** Quais vídeos contam na retenção; os shorts são uma faixa só. */
  parecidos: string;
  aoVerCurva: () => void;
}

function Linha({ video, parecidos, aoVerCurva }: LinhaProps) {
  const espera = falarDaEspera(video);
  return (
    <TabelaLinha>
      <TabelaCelula className="py-2">
        <a
          href={`https://www.youtube.com/watch?v=${video.video_id}`}
          target="_blank"
          rel="noreferrer"
          className="rounded-etiqueta text-fg hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco"
        >
          {video.titulo || 'Vídeo sem título'}
        </a>
        <span className="block text-pequeno text-fg-3">
          {diaMesAno(video.publicado_em)} · {formatarSeg(video.duracao_seg)}
        </span>
      </TabelaCelula>
      {espera ? (
        <TabelaCelula colSpan={3} className="py-2 text-fg-3">
          {espera}
        </TabelaCelula>
      ) : (
        <>
          <Comparada comparacao={video.views} unidade="%" mostrar={(n) => formatarNumero(Math.round(n))} />
          <Comparada comparacao={video.retencao} unidade="pontos" mostrar={porcento} quais={parecidos} />
          <TabelaCelula className="py-2 text-right">
            <Button
              type="button"
              variant="secundario"
              size="pq"
              aria-label={`Ver a curva de ${video.titulo || 'vídeo sem título'}`}
              onClick={aoVerCurva}
            >
              Ver a curva
            </Button>
          </TabelaCelula>
        </>
      )}
    </TabelaLinha>
  );
}

interface ComparadaProps {
  comparacao: ComparacaoComOCanal | null;
  unidade: '%' | 'pontos';
  mostrar: (n: number) => string;
  quais?: string;
}

function Comparada({ comparacao, unidade, mostrar, quais }: ComparadaProps) {
  if (!comparacao) return <TabelaCelula className="py-2 text-fg-3">Sem público no período.</TabelaCelula>;
  const diferenca = falarDaDiferenca(comparacao, unidade);
  return (
    <TabelaCelula className="py-2">
      <span className="num font-semibold">{mostrar(comparacao.valor)}</span>
      {diferenca && <span className="text-fg-2"> · {diferenca}</span>}
      <span className="block text-pequeno text-fg-3">{falarDaBase(comparacao, mostrar, quais)}</span>
    </TabelaCelula>
  );
}
