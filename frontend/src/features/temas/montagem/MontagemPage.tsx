import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ConfirmDialog, useConfirmacao } from '@/components/ui/confirm-dialog';
import { PEDIDO_DE_DESCARTE } from '@/components/ui/dialog';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { EstadoCarregando, EstadoVazio } from '@/components/ui/estado-vazio';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import type { PassagemComOrigem } from '@/features/editor/api/temas';
import { mensagemErro } from '@/lib/mensagemErro';
import { formatarDuracao } from '@/lib/utils';
import { Icon } from '@/upgrade/Icon';
import { useDefinirChrome } from '@/upgrade/UpgradeChrome';
import { temposDaPassagem } from '../OrigemDaPassagem';
import { usePassagensGuardadas } from '../usePassagensGuardadas';
import type { EstadoDaGravacao } from './filaDeGravacao';
import { ItemDoVideo, type Sentido } from './ItemDoVideo';
import type { ItemDaMontagem, Montagem } from './montagensApi';
import { PassagensParaEscolher } from './PassagensParaEscolher';
import { mesmoPedaco, duracaoTotal, itemDaPassagem, moverItem, passagensParaEscolher } from './regrasDaMontagem';
import { useGerarVideo, useMontagem, useRoteiro } from './useMontagem';
import { VideoDoRoteiro } from './VideoDoRoteiro';

/** RN-66: escolher e ordenar as passagens de um tema para um vídeo, e gerá-lo (RN-69). */
export function MontagemPage() {
  const { temaId = '' } = useParams();
  const montagem = useMontagem(temaId);
  const guardadas = usePassagensGuardadas();
  const tema = montagem.data?.tema;
  useDefinirChrome({ titulo: 'Montar vídeo', sobretitulo: tema && `Tema: ${tema}` }, [tema]);

  return (
    <div className="flex flex-col gap-4 text-fg">
      <LinkDeAcao asChild className="self-start">
        <Link to={`/temas?tema=${temaId}`}>
          <Icon name="arrow-left" size={14} />
          Voltar para Temas
        </Link>
      </LinkDeAcao>
      <Conteudo temaId={temaId} montagem={montagem} guardadas={guardadas} />
    </div>
  );
}

interface ConteudoProps {
  temaId: string;
  montagem: ReturnType<typeof useMontagem>;
  guardadas: ReturnType<typeof usePassagensGuardadas>;
}

function Conteudo({ temaId, montagem, guardadas }: ConteudoProps) {
  const erro = (!montagem.data && montagem.error) || (!guardadas.data && guardadas.error);
  if (erro) {
    return (
      <EstadoDeErro
        titulo="Não foi possível abrir a montagem"
        motivo={mensagemErro(erro, 'O backend não respondeu. Tente de novo.')}
        aoTentar={() => {
          void montagem.refetch();
          void guardadas.refetch();
        }}
      />
    );
  }
  if (!montagem.data || !guardadas.data) return <EstadoCarregando frase="Buscando as passagens do tema…" />;
  return <Roteiro key={temaId} montagem={montagem.data} passagens={guardadas.data.passagens} />;
}

function Roteiro({ montagem, passagens }: { montagem: Montagem; passagens: PassagemComOrigem[] }) {
  const { itens, gravacao, saida, mudar, tentarDeNovo, gravarJa } = useRoteiro(montagem.tema_id, montagem.itens);
  const [arrasto, setArrasto] = useState<{ de: number; sobre: number } | null>(null);
  const [andou, setAndou] = useState<{ id: string; sentido: Sentido; para: number } | null>(null);
  const confirmacao = useConfirmacao();
  const semVideo = new Set(montagem.sem_video);
  const gerar = useGerarVideo(montagem.tema_id, gravarJa);

  const mover = (de: number, para: number) => {
    if (de !== para) mudar(moverItem(itens, de, para));
  };
  const andar = (indice: number, sentido: Sentido) => {
    const para = sentido === 'subir' ? indice - 1 : indice + 1;
    setAndou({ id: itens[indice].passagem_id, sentido, para: para + 1 });
    mover(indice, para);
  };
  const tirar = (item: ItemDaMontagem) =>
    confirmacao.executarOuPedir(pedidoDeTirar(item, passagens), () =>
      mudar(itens.filter((i) => i.passagem_id !== item.passagem_id)),
    );

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <PassagensParaEscolher
        passagens={passagensParaEscolher(passagens, montagem.tema_id, itens)}
        semVideo={semVideo}
        haNoVideo={itens.length > 0}
        onAdicionar={(p) => mudar([...itens, itemDaPassagem(p)])}
      />
      <section aria-labelledby="titulo-do-video" className="flex min-w-0 flex-col gap-3">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <h2 id="titulo-do-video" className="text-linha text-fg">
            O vídeo
          </h2>
          <p className="text-pequeno text-fg-2">
            {itens.length === 1 ? '1 passagem' : `${itens.length} passagens`} ·{' '}
            <span className="font-mono tabular-nums">{formatarDuracao(duracaoTotal(itens))}</span>
          </p>
          <Gravacao estado={gravacao} aoTentar={tentarDeNovo} />
        </div>
        {itens.length > 0 ? (
          <VideoDoRoteiro
            video={montagem.video}
            semVideo={itens.filter((i) => semVideo.has(i.passagem_id)).length}
            gerando={gerar.isPending}
            onGerar={() => gerar.mutate()}
          />
        ) : null}
        {/* Quem não vê a lista se mexer ouve onde a passagem parou. */}
        <p role="status" className="sr-only">
          {andou ? `Passagem na posição ${andou.para} de ${itens.length}` : ''}
        </p>
        {itens.length === 0 ? (
          <EstadoVazio
            icone="film"
            titulo="Nenhuma passagem no vídeo ainda"
            descricao="Adicione as passagens do tema. A ordem desta lista é a ordem do vídeo."
          />
        ) : (
          <ol className="flex flex-col gap-3">
            {itens.map((item, indice) => (
              <ItemDoVideo
                key={item.passagem_id}
                item={item}
                posicao={indice + 1}
                total={itens.length}
                semVideo={semVideo.has(item.passagem_id)}
                andou={andou?.id === item.passagem_id ? andou : null}
                arrastando={arrasto?.de === indice}
                alvo={arrasto?.sobre === indice}
                onMudar={(mudanca) => mudar(itens.map((i) => (i === item ? { ...i, ...mudanca } : i)))}
                onAndar={(sentido) => andar(indice, sentido)}
                onTirar={() => tirar(item)}
                onPegar={() => setArrasto({ de: indice, sobre: indice })}
                onPassarPorCima={() => {
                  if (arrasto && arrasto.sobre !== indice) setArrasto({ ...arrasto, sobre: indice });
                }}
                onSoltarAqui={() => {
                  if (arrasto) mover(arrasto.de, indice);
                  setArrasto(null);
                }}
                onLargar={() => setArrasto(null)}
              />
            ))}
          </ol>
        )}
      </section>
      <ConfirmDialog pedido={confirmacao.pedido} onCancel={confirmacao.cancelar} onConfirm={confirmacao.confirmar} />
      <ConfirmDialog
        pedido={saida.perguntar ? PEDIDO_DE_DESCARTE : null}
        onCancel={saida.ficar}
        onConfirm={saida.descartar}
      />
    </div>
  );
}

/** Só pergunta quando tirar do vídeo apaga algo que não volta. */
function pedidoDeTirar(item: ItemDaMontagem, passagens: PassagemComOrigem[]) {
  // Pelo pedaço, em qualquer tema: é assim que o backend decide se o vídeo sai do disco.
  const ultimaCopia = !passagens.some((p) => mesmoPedaco(p, item));
  if (!ultimaCopia && !item.pergunta.trim()) return null;
  return {
    titulo: 'Tirar do vídeo?',
    detalhe: temposDaPassagem(item),
    descricao: ultimaCopia
      ? 'Esta passagem já não está em nenhum tema: esta é a última cópia. A fala, a pergunta e o vídeo guardado dela são apagados.'
      : 'A pergunta que você escreveu é apagada. A passagem continua guardada em Temas.',
    confirmLabel: 'Tirar do vídeo',
    tone: 'danger' as const,
  };
}

function Gravacao({ estado, aoTentar }: { estado: EstadoDaGravacao; aoTentar: () => void }) {
  if (estado.situacao !== 'falhou') {
    return (
      <p role="status" className="ml-auto text-pequeno text-fg-3">
        {estado.situacao === 'salvo' ? 'Tudo salvo' : 'Salvando…'}
      </p>
    );
  }
  return (
    <p role="alert" className="flex w-full flex-wrap items-center gap-x-3 text-pequeno text-erro">
      Não foi salvo: {mensagemErro(estado.erro, 'o backend não respondeu.')}
      <LinkDeAcao onClick={aoTentar}>Tentar de novo</LinkDeAcao>
    </p>
  );
}
