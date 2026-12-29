import { useEffect, useMemo, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { exportStatusKey } from '@/shared/chavesDeCache';
import { useMutation } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { PASSO_EM_SEGUNDOS } from '@/features/shorts/agendamentoDoLote';
import { FilaDaRede } from '@/features/shorts/FrasesDaFila';
import { LOTE_KEY } from '@/features/shorts/useLotePublicacao';
import { useDataDoAvulso } from './useHorarioSugerido';
import { criarHoraPorEnvio, type ComHora } from './horaPorEnvio';
import { Modal } from '@/components/ui/modal';
import { cn } from '@/lib/utils';
import { resolveThumbUrl } from '@/lib/api';
import { shortsApi, type EnvioAssistido } from '@/features/shorts/shortsApi';
import { conferirDestinoVisto, useCanalVisto, type DestinoVisto } from '@/features/channels/canalVisto';
import { RecusaDoEnvio } from '@/features/shorts/RecusaDoEnvio';
import type { StatusExportCorte } from '@/types/models';
import { pendentesNoTiktok } from './listasDePublicacao';
import { CapaDeOutroVideoNaLinha } from './AvisoDaCapaDeOutroVideo';
import { LoteDoTiktokHorizontal } from './LoteDoTiktokHorizontal';
import { ICONE_DO_CONCEITO, Icon } from '@/upgrade/Icon';
import { pedirGavetaDaFila } from '@/upgrade/useGavetaDaFila';
import { ErroDaApi } from '@/shared/api';
import { mensagemErro } from '@/lib/mensagemErro';

// D-510/D-516/D-517: o TikTok horizontal, no workspace do projeto.
//
// ## A lista é por VÍDEO PRONTO, não por "falta publicar no YouTube"
//
// A primeira versão reusou `cortesProntos`, a lista do botão do YouTube — que
// exclui o que já subiu, porque o YouTube não republica. Para o TikTok isso é o
// avesso do certo: o corte que acabou de ir para o YouTube é justamente o que
// tem MP4 e ainda falta aqui. O sintoma foi exato: os cortes SUMIAM da lista do
// TikTok conforme eram publicados no YouTube.
//
// Agora o critério é ter vídeo final, e o estado dos dois destinos aparece na
// linha como contexto. Filtro e informação são coisas diferentes: uma tira da
// vista, a outra ajuda a decidir.
//
// ## O "em massa" (D-799)
//
// O YouTube publica N cortes numa tacada porque tem API. O TikTok não: cliente
// sem auditoria só posta SELF_ONLY. Por isso o lote é o ROBÔ, em sequência, no
// Chrome do operador — ver `LoteDoTiktokHorizontal`. O login continua sendo
// dele, uma vez só; o robô nunca vê senha.
//
// Cada linha segue com os botões avulsos: "Assistido" para um corte só, e
// "Só o pacote", que abre a pasta, a aba e copia a legenda DAQUELE corte.
//
// ## A capa (D-518)
//
// O TikTok deixa escolher a capa no upload e, sem escolha, congela um frame
// qualquer do vídeo. O corte já tem uma imagem feita — a mesma do YouTube —, e
// ela agora vai dentro da pasta do pacote. A miniatura aqui é conferência: ver
// QUAL imagem vai subir antes de abrir o explorador, e saber quando não há
// nenhuma.

/**
 * D-893: o "publicar sozinho" vale pela ABERTURA do modal. Ele fica montado (o
 * Workspace só o esconde), e o interruptor sobrevivia a fechar e reabrir — a
 * escolha de um dia vazava para o seguinte sem ninguém ver. Fechou, volta ao
 * padrão. D-1022: o padrão é LIGADO — o robô é o único caminho do operador, e
 * o interruptor segue à vista, com o que ele faz escrito ao lado.
 */
export function useInterruptorDaAbertura(open: boolean) {
  const [ligado, setLigado] = useState(true);
  const [aberto, setAberto] = useState(open);
  if (aberto !== open) {
    setAberto(open);
    if (!open) setLigado(true);
  }
  // Fechado nunca vale ligado, já no render que fecha (o reset só vale no próximo).
  return [open && ligado, setLigado] as const;
}

/**
 * D-893: o roteiro parou DEPOIS do clique em Publicar (passo "publicar") — o
 * post pode ter saído. O backend vigia a aba e marca o corte; a linha segura o
 * botão e continua perguntando, para um segundo clique não publicar de novo.
 */
export function paramosNoPublicar(erro: unknown): boolean {
  if (!(erro instanceof ErroDaApi) || erro.status !== 422) return false;
  try {
    return (JSON.parse(erro.corpo) as { detail?: { passo?: string } }).detail?.passo === 'publicar';
  } catch {
    return false;
  }
}

/**
 * O que a linha diz quando o envio falha (D-893): a orientação, não o JSON cru
 * do erro. Parado no Publicar, diz que a aba voltou e que o app marca sozinho.
 */
export function mensagemDoEnvio(erro: unknown): string {
  if (paramosNoPublicar(erro)) {
    return 'O robô clicou em Publicar e a página não confirmou. A aba voltou para a tela: confira lá — o app marca o corte sozinho quando o post aparecer.';
  }
  if (erro instanceof ErroDaApi) {
    try {
      const detalhe = (JSON.parse(erro.corpo) as { detail?: unknown }).detail;
      if (typeof detalhe === 'string') return detalhe;
      const mensagem = (detalhe as { mensagem?: unknown } | undefined)?.mensagem;
      if (typeof mensagem === 'string') return mensagem;
    } catch {
      // corpo que não é JSON: fica a mensagem do erro
    }
  }
  return erro instanceof Error ? erro.message : 'não consegui subir';
}

/**
 * A linha espera a publicação (e pergunta ao servidor) quando a aba ficou
 * vigiada OU quando o roteiro parou depois do clique em Publicar (D-893).
 */
export function esperaPelaPublicacao(
  envio: { isSuccess: boolean; data?: { vigiando?: boolean }; error: unknown },
  publicado: boolean,
) {
  const conferindo = paramosNoPublicar(envio.error) && !publicado;
  return { conferindo, esperando: ((envio.isSuccess && Boolean(envio.data?.vigiando)) || conferindo) && !publicado };
}

interface Props {
  open: boolean;
  onClose: () => void;
  /** Para montar a URL da capa, que o backend serve em `/videos/<projeto>/…`. */
  projetoId: string;
  /** Cortes com MP4 final — o único requisito para montar um pacote. */
  cortes: StatusExportCorte[];
}

/**
 * D-1208: a data que a janela do canal sugeriu não é alteração; a que o operador mexe, é.
 * Fechado, a marca cai junto com a data.
 */
function useDataDosAvulsos(open: boolean) {
  const [agendarPara, setAgendarPara, marcar] = useDataDoAvulso('tiktok_horizontal', open);
  const [mexida, setMexida] = useState(false);
  if (!open && mexida) setMexida(false);
  const peloOperador =
    <T,>(aplicar: (valor: T) => void) =>
    (valor: T) => {
      setMexida(true);
      aplicar(valor);
    };
  // RN-84: cada linha que sai leva a hora do campo, e o campo passa para a próxima vaga.
  const [comHora] = useState(() =>
    criarHoraPorEnvio({
      plataforma: 'tiktok_horizontal',
      mudarCampo: setAgendarPara,
      segurouAHora: paramosNoPublicar,
    }),
  );
  return [agendarPara, peloOperador<string>(setAgendarPara), peloOperador(marcar), mexida, comHora] as const;
}

export function PublicarTiktokModal({ open, onClose, projetoId, cortes }: Props) {
  // Preparados NESTA sessão do modal. O que foi confirmado como publicado vem
  // do servidor (`tiktok_publicado_em`) e sobrevive a fechar e reabrir; o
  // "pacote montado" não precisa sobreviver — refazer é barato.
  const [preparados, setPreparados] = useState<Record<string, boolean>>({});
  // D-580: uma data para os envios avulsos, e não uma por linha: um campo por
  // linha seria a mesma data digitada N vezes. D-934/D-1022: abre na próxima vaga
  // da janela do canal; o lote tem o próprio "Quando".
  const [agendarPara, setAgendarPara, marcarDiaEHora, mexeuNaData, comHora] = useDataDosAvulsos(open);
  // D-834: o "publicar sozinho" era só do lote; agora vale para cada corte também.
  // D-1208: fechado, os dois voltam ao padrão — mexer neles pede confirmação ao sair.
  const [publicarSozinho, setPublicarSozinho] = useInterruptorDaAbertura(open);
  const envio = { agendarPara, publicarSozinho };
  const destino = useCanalVisto(open); // RN-31

  const pendentes = useMemo(() => pendentesNoTiktok(cortes), [cortes]);
  const marcarPreparado = (corteId: string) =>
    setPreparados((atual) => ({ ...atual, [corteId]: true }));

  return (
    <Modal open={open} onClose={onClose} pendente={mexeuNaData || !publicarSozinho} size="lg" title="TikTok — cortes horizontais">
      <div className="space-y-3">
        <p className="text-pequeno leading-relaxed text-fg-2">
          O TikTok aceita 16:9, e o MP4 já existe — é o mesmo que foi para o YouTube, sem
          render novo. O robô sobe pelo navegador dele, fora da tela; a API deles só publica em
          modo privado enquanto o app não passar pela auditoria.
        </p>

        {cortes.length === 0 ? (
          <p className="rounded-ladrilho bg-poco p-3 text-pequeno text-fg-2">
            Nenhum corte com vídeo final ainda. O pacote sai do MP4 exportado.
          </p>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-2 rounded-ladrilho bg-poco px-2.5 py-2">
              <label className="flex items-center gap-1.5 text-micro text-fg-3">
                <input name="agendar"
                  type="checkbox"
                  checked={Boolean(agendarPara)}
                  onChange={(e) => marcarDiaEHora(e.target.checked)}
                />
                Marcar dia e hora
              </label>
              {Boolean(agendarPara) && (
                <DataDosAvulsos agendarPara={agendarPara} onAgendarPara={setAgendarPara} />
              )}
              <label className="flex w-full items-center gap-1.5 text-micro text-fg-3">
                <input name="publicar_sozinho"
                  type="checkbox"
                  checked={publicarSozinho}
                  onChange={(e) => setPublicarSozinho(e.target.checked)}
                />
                Publicar sozinho — o robô aperta Publicar, e só nos cortes cuja capa entrou. Vale
                para o lote e para o botão Assistido de cada corte.
              </label>
            </div>

            <LoteDoTiktokHorizontal
              projetoId={projetoId}
              pendentes={pendentes}
              envio={envio}
              destino={destino}
              onPreparado={marcarPreparado}
              onDisparado={() => {
                onClose();
                pedirGavetaDaFila();
              }}
            />

            <ul className="max-h-[50vh] space-y-1.5 overflow-y-auto">
              {cortes.map((corte) => (
                <LinhaDoCorte
                  key={corte.corte_id}
                  corte={corte}
                  projetoId={projetoId}
                  preparado={Boolean(preparados[corte.corte_id])}
                  envio={envio}
                  destino={destino}
                  comHora={comHora}
                  onPreparado={() => marcarPreparado(corte.corte_id)}
                />
              ))}
            </ul>
          </>
        )}
      </div>
    </Modal>
  );
}

/** A data dos envios avulsos e, ao lado dela, como a fila da rede fica com mais um. */
function DataDosAvulsos({
  agendarPara,
  onAgendarPara,
}: {
  agendarPara: string;
  onAgendarPara: (valor: string) => void;
}) {
  return (
    <>
      <Input name="agendar_para"
        type="datetime-local"
        value={agendarPara}
        step={PASSO_EM_SEGUNDOS}
        onChange={(e) => onAgendarPara(e.target.value)}
        className="w-[210px]"
      />
      <span className="text-micro leading-relaxed text-fg-2">
        O robô liga o “Programar” no Studio e marca a data antes de devolver a aba.
        Cada corte que sai leva esta hora, e o campo passa para a próxima vaga. O lote distribui pelo próprio Quando.
      </span>
      <FilaDaRede plataforma="tiktok_horizontal" entrando={1} />
    </>
  );
}

function LinhaDoCorte({
  corte,
  projetoId,
  preparado,
  envio,
  destino,
  comHora,
  onPreparado,
}: {
  corte: StatusExportCorte;
  projetoId: string;
  preparado: boolean;
  envio: EnvioAssistido;
  destino: DestinoVisto;
  comHora: ComHora;
  onPreparado: () => void;
}) {
  const [copiada, setCopiada] = useState(false);
  const [confirmadoAgora, setConfirmadoAgora] = useState(false);
  const publicado = Boolean(corte.tiktok_publicado_em) || confirmadoAgora;
  const capa = resolveThumbUrl(projetoId, corte.thumbnail_path);

  const confirmar = useMutation({
    mutationFn: () => shortsApi.confirmarTiktokHorizontal(corte.corte_id),
    onSuccess: () => setConfirmadoAgora(true),
  });

  // RN-31: o canal é conferido aqui, no clique, porque o robô (D-540) sobe no que estiver ativo.
  const assistido = useMutation({
    mutationFn: (semCapa: boolean) =>
      comHora(envio.agendarPara, (agendarPara) =>
        conferirDestinoVisto(cliente, destino).then(() => shortsApi.assistidoTiktokHorizontal(corte.corte_id, { ...envio, agendarPara, semCapa }))),
    onSuccess: (dados) => (dados.publicado ? setConfirmadoAgora(true) : onPreparado()),
    onSettled: () => void cliente.invalidateQueries({ queryKey: LOTE_KEY }), // sem esperar: o erro aparece já
  });

  // D-546: com a aba pronta, o backend fica de olho nela, e aqui se pergunta a cada cinco
  // segundos se ele já viu a publicação. D-893: idem no que parou depois do Publicar.
  const { conferindo, esperando: esperandoPublicar } = esperaPelaPublicacao(assistido, publicado);
  const cliente = useQueryClient();
  useEffect(() => {
    if (!esperandoPublicar) return;
    const relogio = setInterval(() => {
      void cliente.invalidateQueries({ queryKey: exportStatusKey(projetoId) });
    }, 5000);
    return () => clearInterval(relogio);
  }, [esperandoPublicar, cliente, projetoId]);

  const abrir = useMutation({
    mutationFn: (semCapa: boolean) => shortsApi.stagingTiktokHorizontal(corte.corte_id, { semCapa }),
    onSuccess: async (dados) => {
      const legenda = [dados.descricao, (dados.hashtags ?? []).join(' ')]
        .filter(Boolean)
        .join('\n\n');
      try {
        if (legenda) {
          await navigator.clipboard.writeText(legenda);
          setCopiada(true);
        }
      } catch {
        // Área de transferência negada (foco, permissão). O texto está no
        // `pacote.txt` da pasta que acabou de abrir — o operador não fica sem
        // ele, só não ganha o atalho.
        setCopiada(false);
      }
      onPreparado();
      // A aba por último: abrir antes tira o foco da página, e a API de
      // clipboard exige documento em foco.
      window.open(dados.url_upload, '_blank', 'noopener');
    },
  });

  return (
    <li
      className={cn(
        'flex flex-wrap items-center gap-2 rounded-ladrilho border px-2.5 py-2',
        publicado
          ? 'border-ok/40 bg-ok/5'
          : 'border-fio bg-painel-solido',
      )}
    >
      {/* D-518: a capa, para o operador conferir antes de abrir o explorador; o clique abre
          a imagem inteira numa aba. */}
      {capa ? (
        <a
          href={capa}
          target="_blank"
          rel="noopener noreferrer"
          title="Ver a capa em tamanho real. Ela também vai na pasta do pacote."
          className="shrink-0 overflow-hidden rounded-etiqueta border border-fio"
        >
          <img src={capa} alt="" width={1280} height={720} loading="lazy" className="h-[24px] w-[42px] object-cover" />
        </a>
      ) : (
        <span
          className="inline-flex shrink-0 items-center gap-1 text-micro text-aviso"
          title="Sem capa, o envio para e pergunta se é para publicar assim mesmo."
        >
          <Icon name="image-off" />
          sem capa
        </span>
      )}
      <span className="font-code text-micro text-fg-2">#{corte.numero}</span>
      <span className="min-w-0 flex-1 truncate text-pequeno">{corte.titulo || 'sem título'}</span>

      {/* D-516: o estado do YouTube é CONTEXTO, não filtro. Saber que o corte já
          subiu lá ajuda a decidir a ordem aqui; escondê-lo por isso era o bug. */}
      {corte.youtube_url_publicado && (
        <span
          className="inline-flex items-center gap-1 text-micro text-fg-3"
          title="Já publicado no YouTube"
        >
          <Icon name="youtube" />
          no YouTube
        </span>
      )}

      {publicado ? (
        <span className="inline-flex items-center gap-1 text-micro font-semibold text-ok">
          <Icon name="check" />
          publicado no TikTok
        </span>
      ) : (
        <>
          {preparado && !abrir.isPending && (
            <span
              className="inline-flex items-center gap-1 text-micro text-fg-2"
              title={copiada ? 'Legenda copiada' : 'A legenda está no pacote.txt'}
            >
              <Icon name="check" />
              pacote pronto
            </span>
          )}
          {/* O assistido vem primeiro e em destaque: é o caminho normal. O
              manual fica ao lado porque depende de seletores de uma página que
              não é nossa — no dia em que o TikTok redesenhar o Studio, ele é o
              que continua funcionando. */}
          <Button variant="secundario"
            size="pq"
            disabled={assistido.isPending || abrir.isPending || conferindo}
            onClick={() => assistido.mutate(false)}
            title={envio.publicarSozinho ? 'Sobe, escreve a legenda, põe a capa e APERTA Publicar (só se a capa entrou).' : 'Sobe o vídeo, escreve a legenda e põe a capa no navegador do robô, e para antes de publicar.'}
          >
            {assistido.isPending ? <Icon name="loader-2" className="animate-spin" /> : <Icon name={envio.publicarSozinho ? ICONE_DO_CONCEITO.publicar : 'bot'} />}
            {assistido.isPending ? 'subindo…' : envio.publicarSozinho ? 'Publicar com o robô' : 'Assistido'}
          </Button>
          <Button
            variant="secundario"
            size="pq"
            disabled={abrir.isPending || assistido.isPending}
            onClick={() => abrir.mutate(false)}
            title="Só monta o pacote, abre a pasta, copia a legenda e abre a aba. Você sobe à mão."
          >
            {abrir.isPending ? <Icon name="loader-2" className="animate-spin" /> : <Icon name="package" />}
            {preparado ? 'abrir' : 'Só o pacote'}
          </Button>
          {/* D-546: continua aqui como retaguarda. A vigilia devolve "nao sei"
              tanto para "nao publicou" quanto para "nao consegui ver" — aba
              fechada, meia hora de espera — e nesses casos a marca precisa de
              alguem que SAIBA. Errar para menos custa este clique; errar para
              mais apaga o MP4, porque a marca libera a limpeza (D-512). */}
          <Button
            size="pq"
            variant="secundario"
            disabled={confirmar.isPending}
            onClick={() => confirmar.mutate()}
            title="Libera a limpeza automática deste MP4. Sem isto ele fica no disco."
          >
            {confirmar.isPending ? <Icon name="loader-2" className="animate-spin" /> : <Icon name="check" />}
            publiquei
          </Button>
        </>
      )}

      {corte.capa_tiktok_fora_do_video && !publicado && <CapaDeOutroVideoNaLinha />}
      {assistido.isPending && (
        <span className="w-full text-micro leading-relaxed text-fg-2">
          Subindo no navegador do robô, fora da tela… num corte longo o TikTok leva minutos para
          processar. Quando a aba ficar pronta, a janela volta para a tela.
        </span>
      )}
      {assistido.isSuccess && (
        <span className="inline-flex w-full flex-wrap items-center gap-1 text-micro text-fg-2">
          {esperandoPublicar ? (
            <>
              <Icon name="loader-2" className="animate-spin" />
              Pronto na aba. Revise e clique em <strong>Publicar</strong> — daqui eu vejo e marco
              sozinho.
            </>
          ) : (
            <>
              <Icon name="check" className="text-ok" />
              Pronto para conferir: {assistido.data.resumo}.
            </>
          )}
          {(assistido.data.avisos ?? []).map((aviso) => (
            <span key={aviso} className="text-aviso">
              {aviso}
            </span>
          ))}
        </span>
      )}
      {assistido.isError && (
        <RecusaDoEnvio className="w-full text-micro leading-relaxed text-aviso" erro={assistido.error}
          mensagem={mensagemDoEnvio(assistido.error)} onPublicarSemCapa={() => assistido.mutate(true)}
        />
      )}
      {abrir.isSuccess && abrir.data?.erro_ao_abrir && (
        <span className="w-full text-micro text-aviso">
          Não consegui abrir a pasta: {abrir.data.pasta}
        </span>
      )}
      {abrir.isError && (
        <RecusaDoEnvio className="w-full text-micro text-aviso" erro={abrir.error}
          mensagem={mensagemErro(abrir.error, 'não consegui montar o pacote')} onPublicarSemCapa={() => abrir.mutate(true)}
        />
      )}
      {abrir.isSuccess && !publicado && (
        <span className="inline-flex w-full items-center gap-1 text-micro text-fg-2">
          <Icon name="external-link" />
          arraste o MP4 na aba que abriu e confirme em “publiquei”
        </span>
      )}
    </li>
  );
}
