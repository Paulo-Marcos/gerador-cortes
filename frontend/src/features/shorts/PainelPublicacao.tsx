// D-468/469/470: para onde o short pronto vai.
//
// A tela trata os dois modos igual de propósito. Para o operador, "publicar no
// YouTube" e "preparar para o TikTok" são a mesma intenção — o que muda é onde
// o trabalho termina: num caso o vídeo já subiu, no outro abre uma pasta pronta
// para ele colar no celular. O rótulo do botão é o que conta essa diferença.
//
// Os avisos aparecem ANTES do botão. Descobrir que o vídeo passa do limite
// depois de subir é o erro que esta tela existe para evitar.
import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { CanalDeDestino } from '@/features/channels/CanalDeDestino';
import { useCanalVisto } from '@/features/channels/canalVisto';
import type { PacotePublicacao } from './shortsApi';
import {
  useCapaDoShort,
  usePostDoShort,
  usePreviaPublicacao,
} from './useShortsDoCorte';
import { useEscrevendoPost } from './FaltaOTexto';
import { comSegundos } from './capaDoShort';
import { useConfirmarPublicacao, usePublicacoesDoCorte, usePublicarEAtualizar } from './useLotePublicacao';
import { plataformasJaPublicadas } from './selecaoDoLote';
import type { ShortSugerido } from './shortsApi';
import { ConferirAntesDePublicar } from './AvisoDoTrecho';
import { RecusaDoEnvio } from './RecusaDoEnvio';
import { CUSTO_DE_FICAR_SEM_CAPA } from './semCapa';
import { Icon, ICONE_DO_CONCEITO } from '@/upgrade/Icon';
import { mensagemErro } from '@/lib/mensagemErro';

interface Props {
  /** D-565: o short inteiro, e nao so o id — o modal do post precisa dele. */
  short: ShortSugerido;
  /** D-603: de quem é este short — a marca manual é registrada pelo corte. */
  corteId: string;
  /**
   * D-585: quem ABRE o post e a capa agora e de fora.
   *
   * Os dois modais saíram daqui porque o "Finalizar" cuida do post ANTES de
   * este painel existir — ele só é montado quando o short já está
   * renderizado, e o post se escreve enquanto o render corre. Deixá-los aqui
   * obrigaria a montar o painel cedo só para alcançar um modal, e o painel
   * inteiro passaria a ter de saber lidar com um MP4 que ainda não existe.
   */
  onEscreverPost: () => void;
  onEscolherCapa: () => void;
}

/** Sem post, o short sai com o nome dele; o provisório ("Trecho manual") não sai (RN-91). */
function semTextoProprio(semTitulo: boolean, nome: string): string {
  if (semTitulo) return 'falta o título: escreva para poder publicar';
  return `sem texto próprio — vai publicar como "${nome}"`;
}

export function PainelPublicacao({ short, corteId, onEscreverPost, onEscolherCapa }: Props) {
  const shortId = short.id;
  const previa = usePreviaPublicacao(shortId);
  const destino = useCanalVisto(true); // RN-31
  const publicar = usePublicarEAtualizar(corteId, destino);
  const post = usePostDoShort(shortId);
  const escrevendoPost = useEscrevendoPost(shortId, post.data);
  const capa = useCapaDoShort(shortId);
  // D-603: a MESMA query da lista de cartões (mesma chave, mesmo cache): saber
  // o que já subiu não custa uma requisição a mais por painel aberto.
  const publicacoes = usePublicacoesDoCorte(corteId);
  const jaFoi = plataformasJaPublicadas(publicacoes.data?.publicacoes ?? [], shortId);
  const marcar = useConfirmarPublicacao(corteId);

  return (
    <div className="flex flex-col gap-2 p-3">
      {/* D-565 (onda 3): o texto que vai junto com o video.
          Fica ANTES dos destinos porque e a ultima coisa a decidir antes de subir,
          e FORA dos early-returns da previa: o texto nao depende do arquivo estar
          em disco, e prende-lo ali faria um MP4 sumido levar junto o acesso ao
          post, que continua editavel. */}
      <button
        type="button"
        onClick={onEscreverPost}
        className="flex items-center gap-2 rounded-ladrilho border border-fio px-2.5 py-2 text-left transition-colors hover:bg-poco"
      >
        <Icon name="file-text" className="flex-none opacity-70" />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-pequeno font-semibold text-fg">
            {post.data?.titulo || 'Escrever o post'}
          </span>
          <span className="block truncate text-micro text-fg-2">
            {escrevendoPost
              ? 'a IA está escrevendo o post…'
              : post.data?.gerado
                ? `${post.data.hashtags.length} hashtags`
                : semTextoProprio(Boolean(post.data?.sem_titulo), short.titulo)}
          </span>
        </span>
      </button>

      {/* D-565 (onda 4): o quadro que a plataforma mostra na grade do perfil.
          Ao lado do post porque as duas sao a mesma decisao — o que acompanha o
          video — e ambas sao as ultimas antes de subir. */}
      <button
        type="button"
        onClick={onEscolherCapa}
        className="flex items-center gap-2 rounded-ladrilho border border-fio px-2.5 py-2 text-left transition-colors hover:bg-poco"
      >
        <Icon name="image" className="flex-none opacity-70" />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-pequeno font-semibold text-fg">
            {capa.data?.tem_capa ? 'Capa escolhida' : 'Escolher a capa'}
          </span>
          <span className="block truncate text-micro text-fg-2">
            {capa.data?.tem_capa
              ? `o quadro de ${comSegundos(capa.data.instante_seg)}`
              : `sem capa — ${CUSTO_DE_FICAR_SEM_CAPA}`}
          </span>
        </span>
      </button>

      <ConferirAntesDePublicar short={short} />

      {previa.isLoading && <p className="text-pequeno text-fg-2">Montando os pacotes…</p>}
      {previa.isError && (
        <p className="text-pequeno text-fg-3">
          {mensagemErro(previa.error, 'não consegui montar os pacotes')}
        </p>
      )}

      <CanalDeDestino canal={destino.canal} />
      {(previa.data?.pacotes ?? []).map((pacote) => (
        <Destino
          key={pacote.plataforma}
          pacote={pacote}
          ocupado={publicar.isPending}
          jaPublicado={jaFoi.has(pacote.plataforma)}
          marcando={marcar.isPending}
          onPublicar={() => publicar.mutate({ shortId, plataforma: pacote.plataforma })}
          onMarcar={() => marcar.mutate({ alvoId: shortId, plataforma: pacote.plataforma })}
        />
      ))}
      {publicar.isSuccess && (
        <p className="text-pequeno text-ok">
          {publicar.data?.url ?? publicar.data?.pasta ?? 'pronto'}
        </p>
      )}
      {/* D-588: sucesso com ressalva. O short subiu, mas a capa pode nao ter
          entrado — e so este aviso separa isso de "deu tudo certo". */}
      {publicar.isSuccess &&
        (publicar.data?.avisos ?? []).map((aviso) => (
          <p key={aviso} className="flex items-start gap-1 text-micro text-aviso">
            <Icon name="triangle-alert" className="mt-px" />{aviso}
          </p>
        ))}
      {publicar.isError && (
        <RecusaDoEnvio className="text-pequeno text-fg-3" erro={publicar.error} mensagem={mensagemErro(publicar.error, 'falhou')}
          onPublicarSemCapa={() => publicar.variables && publicar.mutate({ ...publicar.variables, semCapa: true })}
        />
      )}
    </div>
  );
}

function Destino({
  pacote,
  ocupado,
  jaPublicado,
  marcando,
  onPublicar,
  onMarcar,
}: {
  pacote: PacotePublicacao;
  ocupado: boolean;
  jaPublicado: boolean;
  marcando: boolean;
  onPublicar: () => void;
  onMarcar: () => void;
}) {
  const porApi = pacote.modo === 'api';

  return (
    <article className="rounded-ladrilho border border-fio-2 p-2.5">
      <div className="flex items-center gap-2">
        <h4 className="flex-1 truncate text-corpo font-bold">{pacote.rotulo}</h4>
        {/* D-603: o "já está no ar" que só ele sabe.
            Só nos destinos que NÃO são API, e não por capricho: onde a máquina
            sobe sozinha, ela também sabe o resultado; onde o upload termina no
            celular ou num Chrome que travou, a única fonte é ele. */}
        {!porApi &&
          (jaPublicado ? (
            <span className="inline-flex flex-none items-center gap-1 text-micro font-semibold text-ok">
              <Icon name="check" />
              no ar
            </span>
          ) : (
            <MarcaManual ocupado={marcando} onMarcar={onMarcar} />
          ))}
        <Button size="pq" variant="secundario" onClick={onPublicar} disabled={ocupado}>
          {porApi ? <Icon name={ICONE_DO_CONCEITO.publicar} /> : <Icon name="package" />}
          {porApi ? 'publicar' : 'preparar pacote'}
        </Button>
      </div>

      {pacote.avisos.map((aviso) => (
        <p key={aviso} className="mt-1 flex items-start gap-1 text-micro text-aviso">
          <Icon name="triangle-alert" className="mt-px" />{aviso}
        </p>
      ))}

      <p className="mt-1 truncate text-micro text-fg-2" title={pacote.titulo}>
        {pacote.titulo_visivel}
        {pacote.titulo.length > pacote.titulo_visivel.length && '…'}
      </p>
    </article>
  );
}

/**
 * D-603: "já publiquei" em dois cliques.
 *
 * Em dois porque a marca não tem desmarca: dali em diante o lote PULA este
 * par vídeo×rede, e um clique perdido num botão discreto deixaria um short
 * legítimo fora do ar sem ninguém notar — o inverso exato do problema que este
 * botão vem resolver.
 */
function MarcaManual({ ocupado, onMarcar }: { ocupado: boolean; onMarcar: () => void }) {
  const [perguntando, setPerguntando] = useState(false);

  if (!perguntando) {
    return (
      <Button
        size="pq"
        variant="fantasma"
        onClick={() => setPerguntando(true)}
        title="marcar que este short já foi publicado à mão, fora do app"
      >
        já publiquei
      </Button>
    );
  }

  return (
    <span className="flex flex-none items-center gap-1">
      <Button
        size="pq"
        variant="fantasma"
        disabled={ocupado}
        onClick={() => {
          onMarcar();
          setPerguntando(false);
        }}
        className="text-ok"
      >
        <Icon name="check" />
        confirmar
      </Button>
      <Button size="pq" variant="fantasma" onClick={() => setPerguntando(false)}>
        não
      </Button>
    </span>
  );
}
