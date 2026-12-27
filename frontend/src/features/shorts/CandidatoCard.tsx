import { Button } from '@/components/ui/button';
import { OverflowMenu } from '@/components/ui/overflow-menu';
import { cn } from '@/lib/utils';
import { SeloDeEstado } from '@/upgrade/SeloDeEstado';
import { APARENCIA, idDoCard, notaVisivel, planoDeAcoes, tomDaNota, type AcaoId } from './estadoDoCandidato';
import type { PalcoShortPreset } from '@/types/presets';
import { LinhaDeAjuste } from './LinhaDeAjuste';
import { ListaDeSegmentos } from './ListaDeSegmentos';
import { efetivos, temColagem, type Segmento } from './segmentosDoShort';
import { PainelPublicacao } from './PainelPublicacao';
import { AvisoDoTrecho } from './AvisoDoTrecho';
import { ProgressoRenderPanel } from './ProgressoRenderPanel';
import { shortVideoUrl, type ShortSugerido, type StatusShort } from './shortsApi';
import { useCapaDoShort, useGanchoPadrao, usePalcoPadrao, useProgressoRender } from './useShortsDoCorte';
import { semMarcas } from '@video-renderer/public-api';
import { useFechoDoShort } from './useFechoDoShort';
import { AcoesRapidasDoShort } from './AcoesRapidasDoShort';
import { Icon } from '@/upgrade/Icon';

// D-492: o card de um candidato, reorganizado.
// Antes: oito botões de peso visual idêntico, todos disponíveis o tempo todo,
// num `BotaoAcao` caseiro que ignorava o kit do projeto. O resultado é o que o
// operador descreveu — "um monte de botão sem organização".
//
// Agora a leitura desce em quatro degraus, e cada um responde uma pergunta:
//
//   IDENTIDADE  o que é este trecho, e quanto vale       (nota, título, gancho)
//   DECISÃO     em que pé está                           (chip de status)
//   AJUSTE      como ele vai ficar                       (recolhido)
//   PRODUÇÃO    o que fazer agora                        (UMA ação em destaque)
//
// O ajuste nasce recolhido de propósito: enquadramento e arranjo são refinos, e
// refino que fica aberto em cinco cards ao mesmo tempo vira parede de controle.

interface Props {
  short: ShortSugerido;
  corteId: string;
  emFoco: boolean;
  ocupado: boolean;
  aberto: boolean;
  onAlternarAjuste: () => void;
  onSelecionar: () => void;
  onTocar: () => void;
  onStatus: (status: StatusShort) => void;
  onBorda: (campo: 'inicio_seg' | 'fim_seg') => void;
  /** RN-62: a janela da câmera se centra no rosto. */
  onAcompanharRosto: (ligado: boolean) => void;
  onEnquadrarPeloRosto: () => void;
  enquadrando: boolean;
  vereditoDoRosto: string;
  onPalco: (presetId: string, payload: PalcoShortPreset | null) => void;
  onSeguirPadrao: () => void;
  /** D-542: abre o modal do palco já neste candidato. */
  onDefinirPalco: () => void;
  /** D-565: abre o modal do gancho já neste candidato. */
  onEscreverGancho: () => void;
  onPrevia: () => void;
  onRenderizar: () => void;
  /** D-604: grava a colagem deste short. `[]` desfaz e volta à janela única. */
  onSegmentos: (segmentos: Segmento[]) => void;
  /** Onde o player está, na timeline do bruto — de onde nasce o pedaço novo. */
  tempoAtualSeg: number;
  /** A duração do bruto, para o pedaço novo não passar do fim. */
  duracaoBrutoSeg: number;
  /** Leva o player até um instante do bruto. */
  onIr: (segundos: number) => void;
}

function mmss(segundos: number): string {
  const total = Math.max(0, Math.round(segundos));
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`;
}

export function CandidatoCard({
  short,
  corteId,
  emFoco,
  ocupado,
  aberto,
  onAlternarAjuste,
  onSelecionar,
  onTocar,
  onStatus,
  onBorda,
  onAcompanharRosto,
  onEnquadrarPeloRosto,
  enquadrando,
  vereditoDoRosto,
  onPalco,
  onSeguirPadrao,
  onDefinirPalco,
  onEscreverGancho,
  onPrevia,
  onRenderizar,
  onSegmentos,
  tempoAtualSeg,
  duracaoBrutoSeg,
  onIr,
}: Props) {
  // Os padrões do corte, lidos do cache que o menu de padrões já carregou: o
  // card mostra o que o trecho HERDA, e não só o que ele gravou.
  const palcoPadrao = usePalcoPadrao(corteId);
  const ganchoPadrao = useGanchoPadrao(corteId);
  const corDoGancho = short.gancho_cor || ganchoPadrao.data?.payload.cor || '';
  // O hook mora AQUI, e nao no pai: e um por candidato, e um laco no pai nao
  // pode chamar hooks. Consulta uma vez ao montar e so entra em polling se
  // achar algo rodando.
  const progresso = useProgressoRender(
    short.id,
    corteId,
    short.status === 'aprovado' || short.status === 'renderizado',
  );
  const renderizando = progresso !== null && !progresso.concluido;
  // D-585: o fecho do short. A capa só entra quando há MP4 em disco — ela é um
  // QUADRO do vídeo, e sem arquivo o modal só saberia dizer "ainda não dá".
  const temArquivo = short.status === 'renderizado' && Boolean(short.arquivo_short_path);
  const fecho = useFechoDoShort(short);
  const capa = useCapaDoShort(short.id, temArquivo);
  const plano = planoDeAcoes(short, renderizando);
  const aparencia = APARENCIA[short.status];

  const acoes: Record<AcaoId, { rotulo: string; icone: React.ReactNode; ao: () => void }> = {
    aprovar: { rotulo: 'Aprovar', icone: <Icon name="check" />, ao: () => onStatus('aprovado') },
    rejeitar: { rotulo: 'Rejeitar', icone: <Icon name="x" />, ao: () => onStatus('rejeitado') },
    voltar: { rotulo: 'Voltar para sugerido', icone: <Icon name="undo-2" />, ao: () => onStatus('sugerido') },
    // D-746: o verbo do RESULTADO — "gerar" não diz o que sai do clique.
    previa: { rotulo: 'Renderizar prévia', icone: <Icon name="eye" />, ao: onPrevia },
    refazerPrevia: { rotulo: 'Renderizar prévia de novo', icone: <Icon name="eye" />, ao: onPrevia },
    // D-585: finalizar dispara o render E a IA escreve o post, sem modal. O
    // texto não depende do arquivo, então esses minutos de render são
    // justamente o tempo em que ele se escreve — revisar fica no painel.
    finalizar: {
      rotulo: 'Renderizar short',
      icone: <Icon name="clapperboard" />,
      ao: () => fecho.finalizar(onRenderizar),
    },
    // Refazer NÃO mexe no post: o texto já existe, e o que se está refazendo é
    // o arquivo.
    refazerFinal: { rotulo: 'Renderizar short de novo', icone: <Icon name="clapperboard" />, ao: onRenderizar },
  };

  // D-495: rejeitado COLAPSA. Ele ja foi decidido — manter o card inteiro
  // ocupando a coluna faz o operador rolar por cima do que descartou para
  // chegar no que interessa. Uma linha basta para lembrar que existe e permitir
  // voltar atras.
  if (short.status === 'rejeitado') {
    return (
      <article id={idDoCard(short.id)}
        onClick={onSelecionar}
        className={cn(
          'flex cursor-pointer items-center gap-2 rounded-ladrilho border px-3 py-1.5 opacity-70 transition-opacity hover:opacity-100',
          emFoco ? 'border-iris' : 'border-fio-2',
          'bg-poco',
        )}
      >
        <span className="font-code text-micro tabular-nums text-fg-2">
          {notaVisivel(short)}
        </span>
        <span
          className="min-w-0 flex-1 truncate text-pequeno text-fg-3 line-through"
          title={short.titulo}
        >
          {short.titulo}
        </span>
        <span className="flex-none font-code text-micro tabular-nums text-fg-2">
          {mmss(short.inicio_seg)} · {Math.round(short.duracao_seg)}s
        </span>
        <Button
          variant="fantasma"
          size="pq"
          disabled={ocupado}
          onClick={(e) => {
            e.stopPropagation();
            onStatus('sugerido');
          }}
        >
          <Icon name="undo-2" />
          Voltar
        </Button>
      </article>
    );
  }

  return (
    <article id={idDoCard(short.id)}
      onClick={onSelecionar}
      onFocusCapture={onSelecionar}
      className={cn(
        'cursor-pointer rounded-cartao border bg-painel-solido transition-shadow',
        emFoco
          ? 'border-iris shadow-topo'
          : 'border-fio-2 hover:border-fg-3',
      )}
    >
      {/* ── Identidade ─────────────────────────────────────────────── */}
      <header className="flex items-start gap-2.5 p-3 pb-2">
        <span
          title={short.origem === 'manual' ? 'Trecho seu — sem nota da IA' : 'Nota da IA'}
          className={cn(
            'grid h-9 w-9 flex-none place-items-center rounded-ladrilho font-code text-linha font-bold tabular-nums',
            tomDaNota(short) === 'ok' && 'bg-ok/13 text-ok',
            tomDaNota(short) === 'info' && 'bg-info/13 text-info',
            tomDaNota(short) === 'inerte' && 'bg-poco text-fg-2',
          )}
        >
          {notaVisivel(short)}
        </span>

        <div className="min-w-0 flex-1">
          <h3 className="truncate text-corpo font-bold leading-tight" title={short.titulo}>
            {short.titulo}
          </h3>
          {short.gancho && (
            <p className="mt-0.5 line-clamp-2 text-pequeno italic leading-snug text-fg-3">
              “{short.gancho}”
            </p>
          )}
          {/* D-565: o gancho de ABERTURA — o que vai virar pixel nos primeiros
              segundos. Fica na identidade, e nao no bloco de ajuste, porque e
              CONTEUDO: decide o que o short promete, nao como ele fica.

              Uma linha so, que abre o modal. Um campo de texto aqui reabriria a
              parede de controles que a D-492 desfez — em cinco cards ao mesmo
              tempo. */}
          <button
            type="button"
            disabled={ocupado}
            onClick={(e) => {
              e.stopPropagation();
              onEscreverGancho();
            }}
            title="Escrever o gancho que aparece nos primeiros segundos"
            // D-568: vazio, precisa PARECER um botão.
            //
            // A D-565 acertou em deixar uma linha só — um campo de texto aqui
            // reabriria a parede de controles que a D-492 desfez, em cinco
            // cards ao mesmo tempo. Mas "sem gancho na abertura" em cinza, sem
            // borda, lia-se como uma etiqueta descrevendo um fato, e não como
            // um lugar onde clicar: "não aparece em nenhum lugar a opção".
            //
            // Preenchido ele volta a ser texto, que é o certo — ali o conteúdo
            // é o assunto, e a moldura seria ruído sobre algo já resolvido.
            className={cn(
              'mt-1 flex w-full items-center gap-1 rounded-pilula px-2 py-0.5 text-left text-micro leading-snug transition-colors hover:bg-poco disabled:opacity-45',
              short.gancho_tela
                ? 'text-fg'
                : 'border border-dashed border-fio-2 text-fg-2 hover:border-iris hover:text-fg',
            )}
          >
            {short.gancho_tela ? (
              // D-581: a AMOSTRA da cor no lugar do ícone genérico.
              //
              // A cor do gancho existe para ele não se confundir com a legenda
              // — e escondê-la atrás de um modal deixaria o operador sem saber,
              // varrendo cinco cards, qual trecho já ganhou cor e qual ainda
              // sai branco. O ponto responde isso sem ele abrir nada.
              <span
                aria-hidden
                title={
                  corDoGancho
                    ? `Gancho em ${corDoGancho}${short.gancho_cor ? '' : ' (do padrão do corte)'}`
                    : 'Gancho em branco (o padrão)'
                }
                className="h-2.5 w-2.5 flex-none rounded-full border border-fio-2 bg-[color:var(--cor)]"
                // A cor HERDADA: lida só do trecho, o ponto ficava branco em
                // todo card que segue o gancho padrão — e trocar o padrão
                // parecia não mudar nada.
                style={{ '--cor': corDoGancho || '#ffffff' } as import('react').CSSProperties}
              />
            ) : (
              <Icon name="plus" className="flex-none opacity-70" />
            )}
            <span className="truncate">
              {semMarcas(short.gancho_tela ?? '') || 'escrever o gancho da abertura'}
            </span>
          </button>
        </div>

        <div className="flex flex-none flex-col items-end gap-1">
          <SeloDeEstado tom={aparencia.tom}>{aparencia.rotulo}</SeloDeEstado>
          {short.origem === 'manual' && (
            <span
              className="font-code text-micro text-fg-2"
              title="Marcado por você — a regeração não apaga"
            >
              seu
            </span>
          )}
        </div>
      </header>

      {/* R4: as etapas do short, no vocabulário da tira do corte. Ficam com o
          que o CARTÃO sabe sem consulta nova: gancho, prévia, render e capa —
          o bruto é do corte, e o post exigiria uma chamada por cartão. */}
      <div className="flex flex-wrap items-center gap-1 px-3 pb-1.5">
        {[
          { sigla: 'GANCHO', feito: Boolean(short.gancho_tela) },
          { sigla: 'PRÉVIA', feito: Boolean(short.arquivo_previa_path) },
          { sigla: 'RENDER', feito: short.status === 'renderizado' && Boolean(short.arquivo_short_path) },
          { sigla: 'CAPA', feito: Boolean(capa.data?.tem_capa) },
        ].map((etapa) => (
          <span
            key={etapa.sigla}
            title={`${etapa.sigla.toLowerCase()} — ${etapa.feito ? 'feito' : 'pendente'}`}
            className={cn(
              'grid h-[18px] place-items-center rounded-etiqueta px-1.5 font-code text-micro font-bold',
              etapa.feito
                ? 'bg-ok/13 text-ok'
                : 'border border-fio text-fg-2',
            )}
          >
            {etapa.sigla}
          </span>
        ))}
      </div>

      {/* ── Números que decidem, numa linha só ─────────────────────── */}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 pb-2 font-code text-micro tabular-nums text-fg-2">
        <span className="font-semibold text-fg-3">
          {mmss(short.inicio_seg)} → {mmss(short.fim_seg)}
        </span>
        {/* D-604: a duração é a LÍQUIDA, que o backend já manda somada. Num short
            colado ela é MENOR que o span ao lado, e é isso que o operador precisa
            ver — o limite do Shorts é sobre o vídeo, não sobre o envelope. */}
        <span>{Math.round(short.duracao_seg)}s</span>
        {temColagem(short) && (
          <span
            className="rounded-etiqueta bg-iris-suave px-1.5 py-0.5 text-micro font-semibold text-iris-2"
            title="Este short é montado por segmentos separados do bruto. O que fica entre eles não entra."
          >
            {efetivos(short).length} segmentos
          </span>
        )}
        {/* D-558: o "50%" do enquadramento saiu daqui junto com o controle.
            Ele mostrava onde a janela 9:16 se centra no quadro cru — número que
            só age quando o trecho NÃO tem palco, e que num trecho com palco
            ficava na linha dos que decidem sem decidir nada. */}
        <div className="flex-1" />
        <Button
          variant="fantasma"
          size="pq"
          onClick={(e) => {
            e.stopPropagation();
            onAlternarAjuste();
          }}
        >
          <Icon name="move-horizontal" />
          {aberto ? 'ocultar ajustes' : 'ajustar'}
        </Button>
      </div>

      {short.justificativa && !aberto && (
        <p className="px-3 pb-2 text-pequeno leading-relaxed text-fg-2">{short.justificativa}</p>
      )}

      {/* ── Ajuste: recolhido, porque é refino ─────────────────────── */}
      {aberto && (
        <LinhaDeAjuste
          short={short}
          ocupado={ocupado}
          onBorda={onBorda}
          onAcompanharRosto={onAcompanharRosto}
          onEnquadrarPeloRosto={onEnquadrarPeloRosto}
          enquadrando={enquadrando}
          vereditoDoRosto={vereditoDoRosto}
          onPalco={onPalco}
          onSeguirPadrao={onSeguirPadrao}
          nomeDoPadrao={palcoPadrao.data?.nome ?? ''}
          onDefinirPalco={onDefinirPalco}
        />
      )}

      {/* D-604: os pedaços ficam DENTRO do ajuste, e não no corpo do card.
          São a decisão mais fina do trecho — mexer nela é refino, do mesmo nível
          das bordas —, e oito cards mostrando listas de pedaços reconstruiriam a
          parede de controles que a D-492 desmontou. */}
      {aberto && (
        <div className="border-t border-fio px-3 py-2">
          <ListaDeSegmentos
            short={short}
            tempoAtualSeg={tempoAtualSeg}
            duracaoBrutoSeg={duracaoBrutoSeg}
            ocupado={ocupado}
            onGravar={onSegmentos}
            onIr={onIr}
          />
        </div>
      )}

      {/* ── Produção: uma ação em destaque ─────────────────────────── */}
      <footer className="flex flex-wrap items-center gap-1.5 border-t border-fio p-3">
        <Button
          variant="secundario"
          size="pq"
          disabled={ocupado}
          onClick={(e) => {
            e.stopPropagation();
            onTocar();
          }}
        >
          <Icon name="play" />
          Assistir
        </Button>

        <div className="flex-1" />

        {plano.secundarias.map((id) => (
          <Button
            key={id}
            // D-746: secundária em peso fantasma — o primário é o único cheio.
            variant="fantasma"
            size="pq"
            disabled={ocupado}
            onClick={(e) => {
              e.stopPropagation();
              acoes[id].ao();
            }}
          >
            {acoes[id].icone}
            {acoes[id].rotulo}
          </Button>
        ))}

        {plano.principal && (
          <Button variant="secundario"
            size="pq"
            disabled={ocupado}
            onClick={(e) => {
              e.stopPropagation();
              acoes[plano.principal as AcaoId].ao();
            }}
          >
            {acoes[plano.principal].icone}
            {acoes[plano.principal].rotulo}
          </Button>
        )}

        {plano.noMenu.length > 0 && (
          <OverflowMenu
            label="Mais ações deste candidato"
            align="right"
            compact
            items={plano.noMenu.map((id) => ({
              label: acoes[id].rotulo,
              onClick: acoes[id].ao,
              danger: id === 'rejeitar',
            }))}
          />
        )}
      </footer>

      {/* RN-73: no renderizado, quem avisa é o painel de publicação. */}
      {short.status !== 'renderizado' && <AvisoDoTrecho aviso={short.aviso_do_trecho} />}

      {/* D-746 e R4: o motivo do botão apagado fica escrito, e em todo cartão. */}
      {ocupado && !renderizando && (
        <p className="flex items-center gap-1.5 border-t border-fio px-3 py-1.5 text-micro text-aviso">
          <Icon name="ban" className="flex-none" />
          Aguarde: uma gravação, prévia ou render deste corte ainda está em andamento.
        </p>
      )}

      {progresso && <ProgressoRenderPanel progresso={progresso} shortId={short.id} />}

      {short.arquivo_previa_path && short.status !== 'renderizado' && !renderizando && (
        <PlayerDoArquivo
          titulo="prévia · sem filtro"
          src={shortVideoUrl(short.id, 'previa')}
          nota="O filtro entra só no render, junto com o recorte — se viesse depois, mexeria na cor da legenda."
        />
      )}

      {short.status === 'renderizado' && (
        <PlayerDoArquivo
          titulo="final · pronto para publicar"
          src={shortVideoUrl(short.id, 'final')}
        />
      )}

      {short.status === 'renderizado' && (
        <PainelPublicacao
          short={short}
          corteId={corteId}
          onEscreverPost={fecho.abrirPost}
          onEscolherCapa={fecho.abrirCapa}
        />
      )}

      {/* D-900: capa e gancho a um clique. D-585: o lembrete da capa que ficou
          para trás (render que termina depois do post) mora junto, e some
          sozinho assim que a capa existe. */}
      <AcoesRapidasDoShort
        short={short}
        corteId={corteId}
        faltaCapa={temArquivo && capa.data?.tem_capa === false}
        onAbrirCapa={fecho.abrirCapa}
      />

      {fecho.modais}
    </article>
  );
}

/** O MP4 do short, no formato em que ele vai sair. */
function PlayerDoArquivo({
  titulo,
  src,
  nota,
}: {
  titulo: string;
  src: string;
  nota?: string;
}) {
  return (
    <div className="border-t border-fio p-3">
      <p className="mb-1.5 font-code text-micro text-fg-2">
        {titulo}
      </p>
      <video
        src={src}
        controls
        preload="metadata"
        className="mx-auto max-h-[300px] w-auto rounded-ladrilho bg-black"
      />
      {nota && (
        <p className="mt-1.5 text-micro leading-relaxed text-fg-2">{nota}</p>
      )}
    </div>
  );
}
