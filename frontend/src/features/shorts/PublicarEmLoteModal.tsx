// D-564: vários shorts, nas plataformas escolhidas, cada uma no seu passo.
//
// ## A tela tem dois momentos, e não duas telas
//
// Antes do lote, ela é uma ESCOLHA: quais trechos, quais redes. Depois, é um
// PAINEL: onde cada um está. São o mesmo modal porque são o mesmo assunto — e
// porque o operador que acabou de disparar quer ver o que disparou, não voltar
// para uma lista de caixinhas que ele já marcou.
//
// ## Por que as raias aparecem lado a lado
//
// Porque elas correm de verdade em paralelo (uma tarefa por plataforma no
// backend), e uma lista única mentiria sobre isso: o YouTube terminando
// enquanto o TikTok espera um clique pareceria "travado no item 2".
//
// ## O "publiquei"
//
// No Instagram o upload acontece no celular, longe deste app. `sua_vez` é o
// estado honesto para isso — e o botão que o fecha é o único jeito de o app
// saber. Marcar sozinho seria inventar um fato.
import { useMemo } from 'react';
import { Button } from '@/components/ui/button';
import { Modal } from '@/components/ui/modal';
import { cn } from '@/lib/utils';
import { lerAvisosDoShort } from './AvisoDoTrecho';
import { CanalDeDestino } from '@/features/channels/CanalDeDestino';
import { useCanalVisto } from '@/features/channels/canalVisto';
import { motivoDoErro } from './shortsApi';
import type { PublicacaoRegistrada } from './shortsApi';
import { PainelDoLote } from './PainelDoLote';
import { paraEnvio, problemasDasLinhas, resumoDaAgenda, type ModoDeQuando } from './agendaDoLote';
import { Caixa, Interruptor, PLATAFORMAS, rotuloCurto, Secao } from './pecasDoLote';
import { seguraPublicacaoDoInstagram } from './padroesDoLote';
import { useEscolhasDoLote } from './useEscolhasDoLote';
import { QuandoDoLote } from './QuandoDoLote';
import { RoboDoLote } from './RoboDoLote';
import { SemCapaNoLote } from './RecusaDoEnvio';
import { travaSemCapa } from './semCapa';
import { useAgendaDoLote } from './useAgendaDoLote';
import {
  alternar,
  contarEnvios,
  contarRepublicacoes,
  montarAlvos,
  plataformasJaPublicadas,
  shortsPublicaveis,
  type ShortDoLote,
} from './selecaoDoLote';
import {
  useCancelarLote,
  useCriarLote,
  useLoteAtual,
  usePublicacoesDoCorte,
} from './useLotePublicacao';
import { notasDeAgendamento, problemaDoHorario, sugestaoDeHorario } from './agendamentoDoLote';
import { Icon, ICONE_DO_CONCEITO } from '@/upgrade/Icon';
import { pedirGavetaDaFila } from '@/upgrade/useGavetaDaFila';
import { useAgora } from './useAgora';

interface Props {
  open: boolean;
  onClose: () => void;
  /** O corte da prateleira. Sem ele (D-611, central de prontos), o histórico vem em `publicacoes`. */
  corteId?: string;
  shorts: ShortDoLote[];
  /** D-611: o que já subiu, quando a tela já sabe — dispensa a consulta por corte. */
  publicacoes?: PublicacaoRegistrada[];
  /** D-611: a seleção com que o modal abre (use `key` para reabrir limpo). */
  selecaoInicial?: string[];
  plataformasIniciais?: string[];
}

export function PublicarEmLoteModal({
  open,
  onClose,
  corteId,
  shorts,
  publicacoes: publicacoesConhecidas,
  selecaoInicial,
  plataformasIniciais,
}: Props) {
  const escolhas = useEscolhasDoLote(selecaoInicial, plataformasIniciais);
  const { selecionados, plataformas, tiktokAssistido, instagramAssistido, publicarSozinho } = escolhas;
  const { modo, agendarPara, republicar, semCapa, mudar } = escolhas;

  const publicacoes = usePublicacoesDoCorte(corteId ?? '', open && !publicacoesConhecidas);
  const loteAtual = useLoteAtual();
  const criar = useCriarLote();
  const destino = useCanalVisto(open); // RN-31

  const candidatos = useMemo(() => shortsPublicaveis(shorts), [shorts]);
  const registradas = useMemo(
    () => publicacoesConhecidas ?? publicacoes.data?.publicacoes ?? [],
    [publicacoesConhecidas, publicacoes.data],
  );
  const repetidos = contarRepublicacoes(selecionados, plataformas, registradas);
  // Um interruptor ligado que sumiu da tela (a seleção deixou de ter repetido)
  // não pode continuar valendo às escondidas.
  const vaiRepublicar = repetidos > 0 && republicar;
  const envios = contarEnvios(selecionados, plataformas, registradas, vaiRepublicar);

  const lote = loteAtual.data?.lote ?? null;
  const rodando = Boolean(lote && !lote.terminou);
  const podeIrSemCapa = selecionados.length > 0 && travaSemCapa(plataformas);
  // Os interruptores só aparecem quando há TikTok no lote: oferecer opção de
  // uma plataforma que não foi escolhida é ruído com cara de decisão.
  const temTiktok = plataformas.includes('tiktok');
  const temInstagram = plataformas.includes('instagram_reels');
  // O "publicar sozinho" vale para os dois robôs, então basta um deles ligado
  // para a pergunta fazer sentido.
  const temRobo = (temTiktok && tiktokAssistido) || (temInstagram && instagramAssistido);
  const roboNoInstagram = temInstagram && instagramAssistido;
  const seguraInstagram = seguraPublicacaoDoInstagram(roboNoInstagram, selecionados.length, modo);
  const notas = notasDeAgendamento(plataformas, { tiktokAssistido, instagramAssistido });
  const [agora, acertarRelogio] = useAgora(open && modo !== 'agora');
  // D-897: disparado, o lote se acompanha na gaveta da fila, que sobrevive à troca de projeto.
  const acompanharNaFila = () => {
    onClose();
    pedirGavetaDaFila();
  };
  const problemaDoAgendamento =
    modo === 'uma_data' ? problemaDoHorario(agendarPara, plataformas, agora) : null;
  // D-908: a agenda distribuída, calculada antes do clique e ajustável linha a linha.
  const alvos = useMemo(() => montarAlvos(selecionados), [selecionados]);
  const agenda = useAgendaDoLote(alvos, plataformas, open && modo === 'distribuir');
  const problemasDaAgenda = useMemo(
    () => problemasDasLinhas(agenda.linhas, agora),
    [agenda.linhas, agora],
  );
  const resumo = resumoDaAgenda(agenda.linhas);
  // Sem linha com data não há o que publicar; com linha com problema, não ainda.
  const agendaPronta =
    modo !== 'distribuir' ||
    (!agenda.carregando && problemasDaAgenda.size === 0 && resumo.comData > 0);
  const trocarModo = (novo: ModoDeQuando) => {
    acertarRelogio();
    mudar('modo', novo);
    mudar('agendarPara', novo === 'uma_data' ? sugestaoDeHorario() : '');
  };
  // D-1208: o "Descartar" volta ao começo; o rodapé "Fechar" segue guardando a escolha.
  const sairDoLote = () => {
    escolhas.zerar();
    agenda.descartarAjustes();
    onClose();
  };
  const rotuloDoAlvo = (alvoId: string) => {
    const short = candidatos.find((c) => c.id === alvoId);
    return short ? short.titulo || `Trecho ${short.numero}` : alvoId.slice(0, 8);
  };

  return (
    <Modal
      open={open} pendente={!rodando && (escolhas.mudou || agenda.ajustada)}
      onClose={sairDoLote}
      title="Publicar em lote"
      description={<>Cada plataforma anda no próprio passo — o YouTube não espera o clique do TikTok.<CanalDeDestino canal={destino.canal} /></>}
      size="xl"
      footer={
        rodando ? (
          <RodapeDoLoteEmCurso cancelado={Boolean(lote?.cancelado)} />
        ) : (
          <div className="flex items-center gap-2">
            <Button variant="fantasma" size="pq" onClick={onClose}>Fechar</Button>
            <Button variant="secundario" size="pq"
              disabled={
                envios === 0 || criar.isPending || Boolean(problemaDoAgendamento) || !agendaPronta
              }
              title={problemaDoAgendamento ?? undefined}
              onClick={() =>
                criar.mutate({
                  alvos, plataformas, destino,
                  opcoes: {
                    tiktokAssistido: temTiktok && tiktokAssistido,
                    instagramAssistido: temInstagram && instagramAssistido,
                    // Apertar o botão sozinho só existe DENTRO do assistido: sem
                    // robô no volante não há botão nenhum para apertar.
                    publicarSozinho: temRobo && publicarSozinho && !seguraInstagram,
                    agendarPara: modo === 'uma_data' ? agendarPara : '',
                    republicar: vaiRepublicar,
                    semCapa: podeIrSemCapa && semCapa,
                    agenda: modo === 'distribuir' ? paraEnvio(agenda.linhas) : undefined,
                  },
                }, { onSuccess: acompanharNaFila })
              }
            >
              {criar.isPending ? <Icon name="loader-2" className="animate-spin" /> : <Icon name={ICONE_DO_CONCEITO.publicar} />}
              Publicar {envios} {envios === 1 ? 'envio' : 'envios'}
            </Button>
          </div>
        )
      }
    >
      <div className="space-y-4">
        {criar.isError && (
          <p className="rounded-ladrilho bg-poco p-2.5 text-pequeno text-fg-3">
            {motivoDoErro(criar.error, 'não consegui criar o lote')}
          </p>
        )}

        {lote && <PainelDoLote raias={lote.raias} corteId={corteId} />}

        {!rodando && (
          <>
            <Secao titulo="Para onde">
              <div className="flex flex-wrap gap-2">
                {PLATAFORMAS.map((p) => (
                  <Caixa
                    key={p.id}
                    marcada={plataformas.includes(p.id)}
                    onClick={() => mudar('plataformas', (atual) => alternar(atual, p.id))}
                    titulo={p.rotulo}
                    nota={p.nota}
                  />
                ))}
              </div>
              {(temTiktok || temInstagram) && (
                <RoboDoLote
                  temTiktok={temTiktok}
                  temInstagram={temInstagram}
                  tiktokAssistido={tiktokAssistido}
                  instagramAssistido={instagramAssistido}
                  publicarSozinho={publicarSozinho}
                  seguraInstagram={seguraInstagram}
                  onTiktok={(ligado) => mudar('tiktokAssistido', ligado)}
                  onInstagram={(ligado) => mudar('instagramAssistido', ligado)}
                  onSozinho={(ligado) => mudar('publicarSozinho', ligado)}
                />
              )}
            </Secao>

            <QuandoDoLote
              modo={modo}
              onModo={trocarModo}
              agendarPara={agendarPara}
              onAgendarPara={(valor) => {
                acertarRelogio();
                mudar('agendarPara', valor);
              }}
              problemaDoAgendamento={problemaDoAgendamento}
              notas={notas}
              linhas={agenda.linhas}
              filas={agenda.filas}
              carregandoAgenda={agenda.carregando}
              erroDaAgenda={agenda.erro}
              problemasDasLinhas={problemasDaAgenda}
              onAjustarLinha={(chave, valor) => {
                acertarRelogio();
                agenda.ajustar(chave, valor);
              }}
              onRecalcular={agenda.recalcular}
              rotuloDoAlvo={rotuloDoAlvo}
            />

            <Secao
              titulo="Quais trechos"
              acao={
                candidatos.length > 0 && (
                  <button
                    type="button"
                    className="text-micro text-iris"
                    onClick={() =>
                      mudar('selecionados', (atual) =>
                        atual.length === candidatos.length ? [] : candidatos.map((c) => c.id),
                      )
                    }
                  >
                    {selecionados.length === candidatos.length ? 'limpar' : 'todos'}
                  </button>
                )
              }
            >
              {candidatos.length === 0 ? (
                <p className="rounded-ladrilho bg-poco p-3 text-pequeno text-fg-2">
                  Nenhum short renderizado ainda. O lote parte do MP4 final.
                </p>
              ) : (
                <ul className="space-y-1.5">
                  {candidatos.map((short) => (
                    <LinhaDoShort
                      key={short.id}
                      short={short}
                      marcado={selecionados.includes(short.id)}
                      jaPublicado={plataformasJaPublicadas(registradas, short.id)}
                      onClick={() => mudar('selecionados', (atual) => alternar(atual, short.id))}
                    />
                  ))}
                </ul>
              )}
              {/* D-590: só aparece quando a seleção tem algo já no ar — é a
                  única hora em que a pergunta tem assunto. Vale para as três
                  plataformas: "já subiu" não quer dizer "subiu certo". */}
              {repetidos > 0 && (
                <div className="rounded-ladrilho bg-poco p-2.5">
                  <Interruptor name="republicar"
                    ligado={republicar}
                    onChange={(ligado) => mudar('republicar', ligado)}
                    titulo={`Republicar ${repetidos} ${repetidos === 1 ? 'envio que já foi' : 'envios que já foram'}`}
                    nota="sobe um vídeo novo; o antigo continua no ar até você apagar na plataforma"
                    alerta
                  />
                </div>
              )}
              {podeIrSemCapa && <SemCapaNoLote ligado={semCapa} onChange={(ligado) => mudar('semCapa', ligado)} />}
            </Secao>
          </>
        )}
      </div>
    </Modal>
  );
}

function LinhaDoShort({
  short,
  marcado,
  jaPublicado,
  onClick,
}: {
  short: ShortDoLote;
  marcado: boolean;
  jaPublicado: Set<string>;
  onClick: () => void;
}) {
  return (
    <li>
      <button
        type="button"
        onClick={onClick}
        aria-pressed={marcado}
        aria-label={short.titulo || `Trecho ${short.numero}`}
        className={cn(
          'flex w-full items-center gap-2.5 rounded-ladrilho border px-2.5 py-2 text-left transition-colors',
          marcado
            ? 'border-iris bg-iris-suave'
            : 'border-fio-2 hover:bg-poco',
        )}
      >
        <span
          className={cn(
            'flex size-4 flex-none items-center justify-center rounded-etiqueta border',
            marcado
              ? 'border-iris bg-iris text-sobre-iris'
              : 'border-fio-2',
          )}
        >
          {marcado && <Icon name="check" />}
        </span>
        <span className="min-w-0 flex-1 truncate text-pequeno">
          {short.titulo || `Trecho ${short.numero}`}
          {short.origem && (
            <span className="ml-1.5 text-micro text-fg-2">· {short.origem}</span>
          )}
        </span>
        {/* RN-73: avisa e não tira da seleção — publicar assim pode ser escolha. */}
        {lerAvisosDoShort(short).map(({ titulo, explicacao }) => (
          <span key={titulo} className="text-micro text-aviso" title={explicacao}>
            {titulo}
          </span>
        ))}
        <span className="flex-none font-code text-micro text-fg-2">
          {Math.round(short.duracao_seg)}s
        </span>
        {/* Já publicado é INFORMAÇÃO, não filtro: o item continua na lista e o
            lote o pula sozinho. Sumir da vista viraria dúvida. */}
        {[...jaPublicado].map((plataforma) => (
          <span
            key={plataforma}
            className="flex-none rounded-etiqueta bg-poco px-1.5 py-0.5 text-micro text-fg-2"
          >
            já em {rotuloCurto(plataforma)}
          </span>
        ))}
      </button>
    </li>
  );
}

/**
 * D-591: o botão precisa DIZER que pegou. O item em curso ainda termina de
 * subir; sem o "cancelando", a espera dele parecia um clique que não fez nada.
 */
function RodapeDoLoteEmCurso({ cancelado }: { cancelado: boolean }) {
  const cancelar = useCancelarLote();
  return (
    <div className="flex items-center gap-2">
      {cancelar.isError && (
        <span className="text-micro text-fg-3">
          não consegui cancelar — tente de novo
        </span>
      )}
      <Button
        variant="fantasma"
        size="pq"
        disabled={cancelar.isPending || cancelado}
        title={cancelado ? 'o item em curso termina; os que esperavam foram cancelados' : undefined}
        onClick={() => cancelar.mutate()}
      >
        {(cancelar.isPending || cancelado) && <Icon name="loader-2" className="animate-spin" />}
        {cancelado ? 'Cancelando…' : 'Cancelar o lote'}
      </Button>
    </div>
  );
}
