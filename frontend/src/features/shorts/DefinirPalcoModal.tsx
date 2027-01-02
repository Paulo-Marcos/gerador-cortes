import { useEffect, useRef, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Modal } from '@/components/ui/modal';
import { cn } from '@/lib/utils';
import type { PalcoShortPreset } from '@/types/presets';
import { EditorDeRecorte } from './EditorDeRecorte';
import { PresetsDoPalco } from './PresetsDoPalco';
import { PalcoDoCorte } from './PalcoDoCorte';
import { CamposDoPalco, EditorDePalco } from './EditorDePalco';
import { CORES_DA_LEGENDA } from './LegendaPrevia';
import { AmostrasDeFonte } from './AmostrasDeFonte';
import { LegendaArrastavel } from './LegendaArrastavel';
import { EstiloNoModal } from '@/features/channels/EstiloNoModal';
import { PalcoDoShortNoModal, tituloDoPalco, usePalcoNoModal, type PalcoDoShort } from './PalcoDoShortNoModal';
import { RascunhoDoPalcoContext } from '@/features/channels/useChannels';
import {
  LARGURA_MAX,
  LARGURA_MIN,
  LARGURA_PASSO,
  aparenciaEfetiva,
  lugarEfetivo,
  temLugarProprio,
  type LugarDaLegenda,
} from './previaLegenda';
import { useSimulacaoDePalco } from './useSimulacaoDePalco';
import { recorteInicial } from './arrastarSlot';
import { EnquadramentoDaPessoa } from './EnquadramentoDaPessoa';
import { useTamanhoDoPalco, type LeituraDoPlano } from './useTamanhoDoPalco';
import { PalcoPrevia } from './PalcoPrevia';
import { SemPalcoAinda } from './SemPalcoAinda';
import { useUltimoPlano } from './relerOPlano';
import { CabecalhoArrastavelNoShort, numerarSecoes, TexturaDoAtual } from './SecoesDoEstilo';
import { mudancaDoArranjo, mudancaDoPalco } from './aplicarPalco';
import { useFotoDoPalco } from './fotoDoPalco';
import { confirmarSemJanela } from './janelasDoPalco';
import { AvisoDoRosto } from './RostoNoTrecho';
import { useArranjosDePalco, usePalcoDoCorte, useTranscricaoDoCorte } from './useShortsDoCorte';
import type { AtualizarShortBody, PlanoDesenhavel, Retangulo, ShortSugerido } from './shortsApi';
import { Icon } from '@/upgrade/Icon';

// D-509: um lugar só para montar a tela do short.
//
// "Hoje me parece tudo muito embolado." Bordas, enquadramento, recortes, moldura e
// arranjo dividiam a mesma fileira: cinco perguntas onde havia uma, COMO ESTA TELA É MONTADA.
// Aqui elas viram uma sequência, na ordem em que se decide:
//   1. como monta   — tela cheia ou dividida (o full/compartilhada do horizontal)
//   2. de onde vem  — o recorte de cada janela sobre o quadro da live
//   3. o tamanho    — a janela no quadro, e quanto da live entra nela
//   4. o fundo      — a cor por trás, da paleta do canal
//   5. preset       — guardar isso com um nome, para o próximo trecho
//
// E a prévia fica ao lado o tempo inteiro: decide-se olhando para o resultado.

const REGIAO: Record<string, string> = {
  pessoa: 'a pessoa',
  tela: 'a tela compartilhada',
  quadro: 'o quadro da live',
};

/** As regiões que os arranjos pedem — as que faz sentido oferecer para marcar. */
const REGIOES_MARCAVEIS = ['pessoa', 'tela'];

interface Props {
  open: boolean;
  onClose: () => void;
  short: ShortSugerido;
  corteId: string;
  /** O plano resolvido — a prévia e os recortes atuais saem dele. */
  plano: PlanoDesenhavel | null;
  leitura?: LeituraDoPlano;
  /** A resolução medida do bruto, para o editor de recorte. */
  fonte: { largura: number; altura: number };
  /** O player do bruto: a prévia desenha os quadros dele. */
  video: React.RefObject<HTMLVideoElement | null>;
  ocupado: boolean;
  gravacaoFalhou?: boolean;
  /** D-563: onde o player parou — a legenda da prévia desenha ESTE instante. */
  tempoAtualSeg: number;
  onAplicar: (mudanca: AtualizarShortBody) => void;
  /**
   * D-594: montar um PRESET em vez do trecho, a partir do menu de padrões.
   *
   * Quem chama guarda as escritas num rascunho; aqui a simulação passa a
   * desenhar esse rascunho, e somem os controles que o preset não guarda —
   * moldura e preset de recortes. Um controle cuja escolha não é salva é pior
   * que um que falta: o operador ajusta, salva, e o preset sai sem aquilo.
   */
  rascunho?: { campos: Record<string, unknown>; titulo: string; rodape: React.ReactNode; palco?: PalcoDoShort };
}

export function DefinirPalcoModal({
  open,
  onClose,
  short,
  corteId,
  plano, leitura,
  fonte,
  video,
  ocupado,
  gravacaoFalhou = false,
  tempoAtualSeg,
  onAplicar: gravar,
  rascunho,
}: Props) {
  const arranjos = useArranjosDePalco(corteId);

  // D-562: mover as janelas dentro do quadro, aqui dentro.
  //
  // O gesto existia na página, sobre a prévia pequena ao lado do player, e o
  // operador gostou dele. O lugar é que era errado: mover uma janela é a mesma
  // decisão que dimensioná-la, e dimensionar já mora na seção 3 daqui. Ter as
  // duas metades em telas diferentes obrigava a sair do modal no meio da
  // decisão — e a prévia da página não é fixa.
  const [movendo, setMovendo] = useState(false);

  // TODAS as regiões do trecho, e não só as que o arranjo recorta: em tela
  // cheia o plano tem uma janela só, e a tela — que a dividida exige — sumia
  // do editor. O mapa dos recortes fica de reserva para um backend antigo.
  const recortesDaFonte: Record<string, Retangulo> =
    plano?.regioes ??
    Object.fromEntries((plano?.recortes ?? []).map((r) => [r.regiao, r.origem]));
  const faltando = REGIOES_MARCAVEIS.filter((regiao) => !(regiao in recortesDaFonte));
  const fonteMedida = fonte.largura > 0 && fonte.altura > 0;

  /** Cria a região que falta num lugar plausível; dali o operador arrasta. */
  const marcarRegiao = (regiao: string) =>
    onAplicar({
      recortes_palco: {
        ...(short.recortes_palco ?? {}),
        [regiao]: recorteInicial(regiao, fonte),
      },
    });

  /** O palco que está na tela, no formato que o preset guarda. */
  const foto = useFotoDoPalco(corteId, short, plano, leitura);

  // D-552: aplicar um preset COPIA os valores — e agora marca de onde vieram.
  //
  // Sem a marca, o operador criava um palco, aplicava, e o select do painel
  // seguia dizendo "ajustado à mão". A marca cai sozinha assim que ele mexer em
  // qualquer um destes campos por fora (o backend cuida disso), porque um
  // rótulo que sobrevive à edição do que descreve passa a mentir.
  const aplicarPreset = (id: string, payload: PalcoShortPreset) =>
    onAplicar(mudancaDoPalco(id, palco.comPalcoDoPreset(payload)));

  const presetDoCorte = usePalcoDoCorte(corteId);
  // D-563: escolher a cor do realce sem ver a legenda seria escolher no escuro —
  // o mesmo defeito do seletor de fundo antes da D-552. O player fica pausado
  // enquanto o modal está aberto (`VideoEspelho`), então o instante é o que ele
  // deixou na régua, e a palavra realçada é a daquele momento.
  const transcricao = useTranscricaoDoCorte(corteId);

  // D-500 aplicada aqui: durante o arraste o backend resolve um plano
  // hipotético e a prévia desenha ESSE. Sem isto o retângulo andaria vazio —
  // o vídeo dentro dele só reflui no refetch, depois de soltar — que é
  // exatamente o defeito que a D-500 corrigiu na página.
  const simulacao = useSimulacaoDePalco(short.id, rascunho?.campos);
  const planoNaTela = simulacao.simulado ?? plano;
  // Só para desenhar. Sem a simulação no que se lembra: na troca de trecho ela é a do anterior.
  const ultimoPlano = useUltimoPlano(short.id, plano, leitura);
  const planoDaPrevia = simulacao.simulado ?? ultimoPlano;

  // O catálogo e o arranjo em uso vêm do PLANO, que resolve as regiões deste
  // trecho (recortes dele e do palco padrão). O catálogo por corte fica só
  // enquanto o plano não chega: julgado pelas regiões do corte, um corte nunca
  // posicionado desabilitava todos os arranjos de um trecho que monta palco.
  const catalogoDeArranjos = planoNaTela?.arranjos ?? arranjos.data?.arranjos ?? [];
  const arranjoEmUso = planoNaTela?.arranjo ?? short.arranjo_palco;

  // O rascunho do arraste vive até o plano novo chegar, como na página: sem isto a última
  // simulação ficava por cima para sempre.
  const descartarSimulacao = simulacao.descartar;
  useEffect(() => descartarSimulacao(), [plano, descartarSimulacao]);

  // D-605: onde a legenda senta, com a cascata já resolvida.
  //
  // O PRÓPRIO do short vence; na falta dele vale o que o plano devolveu (o palco
  // padrão do corte, resolvido no backend); na falta dos dois, o lugar de sempre.
  // A prévia lê daqui, e não do short cru, que ignoraria o padrão do corte. Com o plano a
  // caminho vale o último: arrastar grava os três campos, e o de sempre tomaria o do corte.
  const lugarGravado = lugarEfetivo(
    { x: short.legenda_x, y: short.legenda_y, largura: short.legenda_largura },
    { x: ultimoPlano?.legenda_x, y: ultimoPlano?.legenda_y, largura: ultimoPlano?.legenda_largura },
  );
  // O arraste vive aqui até soltar — a prévia redesenha a cada movimento sem
  // gastar um PATCH por pixel, do mesmo jeito que a simulação do palco faz.
  const [arrastandoLegenda, setArrastandoLegenda] = useState<LugarDaLegenda | null>(null);
  const lugarDaLegenda = arrastandoLegenda ?? lugarGravado;
  const palco = usePalcoNoModal(corteId, open, rascunho?.palco); // D-923/D-960: o do corte, ou o do preset em edição
  const secoes = numerarSecoes({ emPreset: Boolean(rascunho), limpo: palco.estilo === 'limpo' }); // D-937
  const quadroRef = useRef<HTMLDivElement>(null);
  const aparencia = aparenciaEfetiva(short, planoDaPrevia);
  const legendaNoLugarDela = temLugarProprio(short);

  /** Ajuste é PARCIAL: mandar só o bloco na mão apagaria a posição dos outros. */
  const gravarAjuste = (ajustes: Record<string, Retangulo>) =>
    onAplicar({ ajustes_palco: { ...(short.ajustes_palco ?? {}), ...ajustes } });

  // D-559: o tamanho do palco dentro do quadro.
  //
  // Redimensiona a partir dos slots RESOLVIDOS (modelo + ajustes), e não do
  // modelo cru: é assim que cada clique compõe com o anterior e com o que o
  // operador já tinha arrastado à mão. O caminho de volta é limpar os ajustes.
  const { aplicar: onAplicar, ocupacao, esperando, podeAumentar, redimensionar, enquadramento } = useTamanhoDoPalco({
    short, plano, fonte, ocupado, falhou: gravacaoFalhou, relendo: leitura?.isFetching, onAplicar: gravar,
  });

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={rascunho?.titulo ?? 'Definir o palco deste short'}
      size="2xl"
    >
      {!rascunho && <EstiloNoModal alvo="corte" estilo={palco.estilo} origem={palco.origem} ilegivel={palco.ilegivel} onEstilo={palco.setEstilo} />}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_260px]">
        <div className="space-y-4">
          <Secao numero={1} titulo="Como a tela monta">
            <div className="space-y-1">
              {catalogoDeArranjos.map((arranjo) => (
                <button
                  key={arranjo.chave}
                  type="button"
                  // Bloqueado só por falta de região NÃO é bloqueado: o clique
                  // marca o que falta e aplica o arranjo. Travar aqui e mandar
                  // marcar lá embaixo fazia a dividida parecer quebrada.
                  disabled={ocupado || (!arranjo.possivel && !fonteMedida)}
                  onClick={() =>
                    onAplicar(
                      mudancaDoArranjo(
                        arranjo.chave,
                        arranjo.possivel ? [] : faltando,
                        short.recortes_palco ?? {},
                        fonte, arranjoEmUso,
                      ),
                    )
                  }
                  className={cn(
                    'w-full rounded-[8px] border px-2.5 py-2 text-left transition-colors disabled:opacity-45',
                    arranjoEmUso === arranjo.chave
                      ? 'border-iris bg-iris-suave'
                      : 'border-fio hover:bg-poco',
                  )}
                >
                  <div className="flex items-center gap-1.5">
                    <span className="text-[12.5px] font-semibold">{arranjo.nome}</span>
                    {arranjoEmUso === arranjo.chave && (
                      <Icon name="check" className="text-iris-2" />
                    )}
                  </div>
                  {/* O impedimento no lugar do porquê: a opção desabilitada
                      precisa dizer o que falta, senão vira adivinhação. */}
                  <p className="mt-0.5 text-[11px] leading-relaxed text-fg-2">
                    {arranjo.possivel
                      ? arranjo.porque
                      : `${arranjo.impedimento} — clique para marcar e ajuste o retângulo em "De onde vem cada janela".`}
                  </p>
                </button>
              ))}
            </div>
          </Secao>

          <Secao numero={2} titulo="De onde vem cada janela">
            {/* D-570: o RECORTES DO CORTE mudou de casa — estava no topo da
                tela, ocupando o lugar que o palco merecia.
                Ele responde de onde sai cada janela: onde estão a pessoa e a
                tela dentro do quadro do OBS. Por isso os nomes são cenas do OBS
                — eles descrevem a transmissão, não o short. É infraestrutura,
                quase sempre já resolvida pelas regiões marcadas no editor do
                horizontal; o operador raramente precisa tocá-lo, e mesmo assim
                era a primeira pergunta da tela.
                O diagnóstico vem junto, e é o que mais importa aqui: sem região
                marcada o palco usa o quadro inteiro e a moldura da live entra
                no short. Um short torto tem que dizer por que está torto. */}
            {!rascunho && <div className="mb-2 rounded-[7px] border border-fio bg-poco p-2">
              <PalcoDoCorte corteId={corteId} />
            </div>}
            {/* D-552: o preset de RECORTES do canal (o que traz as regiões)
                mudou de lugar. Ele vivia no painel do candidato, ao lado do
                select de palco, e os dois pareciam a mesma coisa — foi assim
                que o operador criou um palco e foi procurá-lo na lista errada.
                Aqui ele está junto do que descreve: de onde sai cada janela. */}
            {!rascunho && (
            <div className="mb-2 flex flex-wrap items-center gap-1.5">
              <span className="font-code text-[10px] text-fg-2">
                preset de recortes
              </span>
              <select name="palco_preset"
                aria-label="Preset de recortes deste short"
                value={short.palco_preset}
                disabled={ocupado || !presetDoCorte.data}
                onChange={(e) => onAplicar({ palco_preset: e.target.value })}
                className="h-7 max-w-[220px] rounded-[7px] border border-fio-2 bg-painel-solido px-2 text-[11.5px] outline-none focus-visible:ring-2 focus-visible:ring-foco disabled:opacity-50"
              >
                <option value="">
                  {presetDoCorte.data?.preset
                    ? `do corte (${presetDoCorte.data.preset})`
                    : 'do corte (nenhum)'}
                </option>
                {presetDoCorte.data?.presets_disponiveis.map((preset) => (
                  <option key={preset.id} value={preset.id}>
                    {preset.nome}
                  </option>
                ))}
              </select>
            </div>
            )}
            {/* O "marque à mão" precisava existir de verdade. O editor só
                arrastava regiões que já havia: sem a tela, a dividida ficava
                bloqueada e o texto mandava marcar num lugar sem botão. */}
            {faltando.length > 0 && (
              <div className="mb-2 flex flex-wrap items-center gap-1.5">
                <span className="font-code text-[10px] text-fg-2">
                  marcar
                </span>
                {faltando.map((regiao) => (
                  <Button
                    key={regiao}
                    size="pq"
                    variant="secundario"
                    disabled={ocupado || !fonteMedida}
                    title={fonteMedida ? undefined : 'Espere o vídeo carregar: o recorte usa a resolução dele.'}
                    onClick={() => marcarRegiao(regiao)}
                  >
                    <Icon name="plus" />
                    {REGIAO[regiao] ?? regiao}
                  </Button>
                ))}
                <span className="text-[11px] text-fg-2">
                  {Object.keys(recortesDaFonte).length === 0
                    ? `Nenhuma região ainda: ${rascunho ? '' : 'escolha um preset de recortes ou '}marque aqui e ajuste o retângulo sobre a live.`
                    : 'A tela dividida precisa da pessoa e da tela.'}
                </span>
              </div>
            )}
            {Object.keys(recortesDaFonte).length > 0 && (
              <>
                {/* Em CHEIA há uma janela só, e escolher a fonte É escolher o
                    enquadramento — não são dois controles. */}
                {arranjoEmUso === 'cheia' && Object.keys(recortesDaFonte).length > 1 && (
                  <div className="mb-2 flex flex-wrap items-center gap-1.5">
                    <span className="font-code text-[10px] text-fg-2">
                      preenche com
                    </span>
                    {Object.keys(recortesDaFonte).map((regiao) => (
                      <Button
                        key={regiao}
                        size="pq"
                        variant="secundario" aria-pressed={short.janela_cheia === regiao}
                        disabled={ocupado}
                        onClick={() => onAplicar({ janela_cheia: regiao })}
                      >
                        {REGIAO[regiao] ?? regiao}
                      </Button>
                    ))}
                  </div>
                )}
                <div
                  className="relative overflow-hidden rounded-[8px] bg-black"
                  style={{ aspectRatio: `${fonte.largura || 16} / ${fonte.altura || 9}` }}
                >
                  <VideoEspelho origem={video} />
                  <EditorDeRecorte
                    recortes={recortesDaFonte}
                    fonte={fonte}
                    ativo
                    onGravar={(recortes) =>
                      onAplicar({
                        recortes_palco: { ...(short.recortes_palco ?? {}), ...recortes },
                      })
                    }
                  />
                </div>
                <p className="mt-1 text-[11px] text-fg-2">
                  Arraste os retângulos sobre o quadro da live. O que você não mexer continua
                  vindo do preset do corte.
                </p>
              </>
            )}
          </Secao>

          {/* D-558: "O enquadramento" saiu daqui, e o operador estava certo.
              O `foco_x` é onde a janela 9:16 se centra no quadro CRU — e o
              `arranjo_short` já dizia, desde que nasceu, que ele "só vale
              quando não há região marcada". Dentro deste modal sempre há: as
              seções 1 e 2 acabaram de definir o arranjo e o recorte de cada
              janela. O controle empurrava um número que o render nunca ia ler.
              Um botão que não faz nada é pior que um botão que falta: ele
              consome atenção e ensina uma mecânica errada.
              O campo continua no banco e continua governando o caminho SEM
              palco — que é o único onde ele age. */}
          <Secao numero={3} titulo="O tamanho e o lugar na tela">
            <div className="flex flex-wrap items-center gap-1.5">
              {enquadramento && <span className="font-code text-micro text-fg-2">janela</span>}
              <Button
                size="pq"
                variant="secundario"
                aria-label="Diminuir o palco"
                disabled={ocupado || !plano || esperando}
                onClick={() => redimensionar('diminuir')}
              >
                <Icon name="minimize-2" />
              </Button>
              <span className="w-[46px] text-center font-code text-[12px] tabular-nums">
                {Math.round(ocupacao * 100)}%
              </span>
              <Button
                size="pq"
                variant="secundario"
                aria-label="Aumentar o palco"
                disabled={ocupado || !plano || esperando || !podeAumentar}
                onClick={() => redimensionar('aumentar')}
              >
                <Icon name="maximize-2" />
              </Button>
              {/* D-562: o mesmo gesto que vivia na página, agora ao lado do
                  controle de tamanho — mover e dimensionar são a mesma decisão,
                  e estavam em duas telas. As alças aparecem sobre a prévia da
                  direita, que é fixa desde a D-558: dá para descer até aqui sem
                  perder de vista o que se está movendo. */}
              <Button
                size="pq"
                variant="secundario" aria-pressed={movendo}
                disabled={ocupado || !plano}
                onClick={() => setMovendo((v) => !v)}
              >
                <Icon name="move" />
                {movendo ? 'movendo' : 'mover no quadro'}
              </Button>
              <Button
                size="pq"
                variant="fantasma"
                disabled={ocupado || !plano}
                onClick={() => onAplicar({ ajustes_palco: {} })}
              >
                voltar ao tamanho do arranjo
              </Button>
            </div>
            <p className="mt-1 text-[11px] text-fg-2">
              Quanto da largura do quadro o vídeo ocupa. Em tela cheia ele cobre os 100% e o
              fundo não aparece; abaixo disso o palco do canal fica visível em volta.
              {movendo && ' Arraste os blocos na prévia ao lado; os cantos redimensionam.'}
            </p>

            <EnquadramentoDaPessoa {...{ enquadramento, corteId, short }} emPreset={Boolean(rascunho)} ocupado={ocupado} />

            {/* D-562: os números vieram junto do arraste, e pelo mesmo motivo.
                Eles eram a metade PRECISA do mesmo gesto e viviam na página; se
                só o arraste tivesse mudado de lugar, eles ficariam sem nenhum
                jeito de aparecer. O arraste aproxima, o campo fecha — é a mesma
                dupla da régua e das bordas finas, só que aqui as duas ficam. */}
            {movendo && planoNaTela && (
              <div className="mt-2 border-t border-fio pt-2">
                <CamposDoPalco
                  slots={planoNaTela.slots}
                  ajustados={planoNaTela.ajustados}
                  ocupado={ocupado}
                  onGravar={gravarAjuste}
                  onDesfazer={() => onAplicar({ ajustes_palco: {} })}
                />
              </div>
            )}
          </Secao>

          {secoes.moldura && (
          <Secao numero={secoes.moldura} titulo="A moldura">
            <select name="moldura"
              aria-label="Moldura do short"
              value={short.moldura}
              disabled={ocupado}
              onChange={(e) => onAplicar({ moldura: e.target.value })}
              className="h-7 rounded-[7px] border border-fio-2 bg-painel-solido px-2 text-[11.5px] outline-none focus-visible:ring-2 focus-visible:ring-foco disabled:opacity-50"
            >
              <option value="palco">Palco do canal</option>
              <option value="nenhuma">Sem moldura</option>
            </select>
            <p className="mt-1 text-[11px] text-fg-2">
              A assinatura do canal em volta do short.
            </p>
          </Secao>
          )}

          {secoes.fundo && (
            <Secao numero={secoes.fundo} titulo="O fundo">
              <TexturaDoAtual short={short} plano={plano} ocupado={ocupado} onAplicar={onAplicar} />
            </Secao>
          )}
          {secoes.palco && <Secao numero={secoes.palco} titulo={tituloDoPalco(palco.estilo)}><PalcoDoShortNoModal palco={palco} emPreset={Boolean(rascunho)} /></Secao>}

          <Secao numero={secoes.legenda} titulo="A legenda">
            {/* D-563: a cor da palavra CORRENTE, e só dela.
                O resto da frase fica branco em short praticamente sempre — é o
                realce que diferencia, e é ele que precisa combinar com o palco.
                Dar cor às duas abriria a porta para uma legenda inteira num tom
                que some sobre o vídeo, e o contorno preto não salva o que já é
                escuro. */}
            <div className="flex flex-wrap items-center gap-1.5">
              {CORES_DA_LEGENDA.map((opcao) => {
                const ativa = (aparencia.cor || CORES_DA_LEGENDA[0].hex) === opcao.hex;
                return (
                  <button
                    key={opcao.hex}
                    type="button"
                    disabled={ocupado}
                    title={opcao.nome}
                    aria-label={`Cor da legenda: ${opcao.nome}`}
                    aria-pressed={ativa}
                    // Clicar na que já está marcada volta ao acento do canal —
                    // é como se desfaz a escolha sem um botão "limpar" só disso.
                    onClick={() =>
                      onAplicar({ legenda_cor: opcao.hex === short.legenda_cor ? '' : opcao.hex })
                    }
                    className={cn(
                      'h-7 w-7 rounded-full border-2 transition-transform disabled:opacity-50',
                      ativa
                        ? 'border-campo ring-2 ring-[var(--cc-fio-campo)]'
                        : 'border-fio-2 hover:scale-110',
                    )}
                    style={{ background: opcao.hex }}
                  />
                );
              })}
            </div>
            <p className="mt-1 text-[11px] text-fg-2">
              A cor da palavra que está sendo dita. O resto da frase fica branco. Dá para ver
              na prévia ao lado enquanto o player anda.
            </p>

            {/* D-563: cada opção desenhada NA PRÓPRIA FONTE.
                Um select com os nomes obrigaria o operador a saber de cabeça
                como "Oswald" se parece — e a diferença entre estas cinco é
                inteiramente visual. O nome sozinho não decide nada. */}
            <div className="mt-2">
              <AmostrasDeFonte
                valor={aparencia.fonte}
                onEscolher={(familia) => onAplicar({ legenda_fonte: familia })}
                rotulo="Fonte da legenda"
                classeDaEscolhida="border-campo bg-vidro-3"
                desabilitado={ocupado}
              />
            </div>
            <p className="mt-1 text-[11px] text-fg-2">
              A fonte da legenda queimada. Passe o mouse para o nome de cada uma.
            </p>

            {/* D-605: ONDE ela senta.
                O relato: "a depender do Palco, ela fica em cima da pessoa". Quem
                decide onde a pessoa aparece no vertical é o arranjo — então o
                lugar da legenda pertence a esta seção, e não a uma tela nova.
                O gesto é ARRASTAR na prévia ao lado, e não digitar dois números:
                a pergunta "está em cima de alguém?" só se responde olhando. */}
            <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-fio pt-2.5">
              <span className="font-code text-[10px] text-fg-2">
                largura
              </span>
              <Button
                size="pq"
                variant="secundario"
                disabled={ocupado || lugarDaLegenda.largura <= LARGURA_MIN}
                onClick={() =>
                  onAplicar({
                    legenda_largura: Math.max(
                      LARGURA_MIN,
                      lugarDaLegenda.largura - LARGURA_PASSO,
                    ),
                  })
                }
                aria-label="Estreitar a legenda"
              >
                <Icon name="minimize-2" />
              </Button>
              <span className="font-code text-[11px] tabular-nums text-fg-2">
                {Math.round(lugarDaLegenda.largura)}%
              </span>
              <Button
                size="pq"
                variant="secundario"
                disabled={ocupado || lugarDaLegenda.largura >= LARGURA_MAX}
                onClick={() =>
                  onAplicar({
                    legenda_largura: Math.min(
                      LARGURA_MAX,
                      lugarDaLegenda.largura + LARGURA_PASSO,
                    ),
                  })
                }
                aria-label="Alargar a legenda"
              >
                <Icon name="maximize-2" />
              </Button>
              {/* Só aparece quando há o que desfazer: um botão "voltar ao
                  padrão" sempre visível sobre um trecho que já segue o padrão é
                  um controle que não faz nada. */}
              {legendaNoLugarDela && (
                <Button
                  size="pq"
                  variant="fantasma"
                  disabled={ocupado}
                  onClick={() =>
                    onAplicar({ legenda_x: 0, legenda_y: 0, legenda_largura: 0 })
                  }
                >
                  {rascunho ? 'voltar ao lugar de sempre' : 'voltar ao lugar do palco'}
                </Button>
              )}
            </div>
            <p className="mt-1 text-[11px] text-fg-2">
              {movendo
                ? 'Solte "mover o palco" para arrastar a legenda: os dois usam o mesmo gesto na prévia.'
                : legendaNoLugarDela
                  ? `Arraste a legenda na prévia para mudar de lugar. ${rascunho ? 'Este preset' : 'Este trecho'} já tem lugar próprio.`
                  : `Arraste a legenda na prévia para tirá-la de cima de quem está no quadro. Sem arrastar, ela ${rascunho ? 'fica no lugar de sempre' : 'segue o palco do corte'}.`}
            </p>
          </Secao>

          {rascunho ? (
            <Secao numero={secoes.preset} titulo="Guardar o preset">
              {rascunho.rodape}
            </Secao>
          ) : (
          <Secao numero={secoes.preset} titulo="Guardar como preset">
            {/* D-567: o ciclo do preset mora em `PresetsDoPalco`.
                Ele era uma classe escondida aqui dentro — 130 linhas, tres
                estados e quatro mutacoes declaradas no topo deste componente, e
                nenhum deles usado em mais lugar nenhum. O que sobrou aqui e o
                que e mesmo deste modal: o numero da secao e a foto do palco de
                agora, que so ele sabe tirar porque so ele conhece os sete
                controles que a compoem. */}
            <PresetsDoPalco
              comoEstaHoje={() => ({ ...foto.tirar(), estilo: palco.estilo, palco: palco.paraPreset() })}
              estilo={palco.estilo}
              onAplicar={aplicarPreset}
              ocupado={ocupado || palco.semLeitura} fotoPronta={foto.pronta && !palco.semLeitura} palcoAberto={palco} antesDeGuardar={(aGuardar, anterior) => confirmarSemJanela(aGuardar, { plano, anterior })}
            />
          </Secao>
          )}
          {secoes.janelasDoAtual && <Secao numero={secoes.janelasDoAtual} titulo={tituloDoPalco('atual')}><PalcoDoShortNoModal palco={palco} /></Secao>}
        </div>

        {/* A prévia acompanha cada decisão. Decidir olhando para o resultado é
            o que dispensa entender a mecânica por trás.

            D-558: e para acompanhar, ela precisa ficar PARADA. Rolando junto com
            as seções, ela já tinha saído da tela quando o operador chegava às
            decisões do fim da lista. Prévia que some na hora de decidir não é prévia.

            `self-start` antes do `sticky`: item de grid estica por padrão, e um
            item da altura da linha inteira não tem para onde grudar. */}
        <div className="flex flex-col items-center gap-1 lg:sticky lg:top-0 lg:self-start">
          <span className="font-code text-[10px] text-fg-2">{planoDaPrevia && !planoNaTela ? 'montando o palco novo…' : 'como vai sair'}</span>
          {/* RN-62: por que a janela não ficou no rosto, quando não ficou. */}
          <AvisoDoRosto plano={planoNaTela} />
          {planoDaPrevia ? (
            // Ao mover, a prévia cresce: as alças de canto ficam sobre a borda
            // do bloco, e num quadro de 220px de largura elas se sobrepõem umas
            // às outras. Foi por isso que redimensionar em tela cheia era
            // impossível de acertar com a mão antes da D-559.
            <div className={cn('w-full', movendo ? 'max-w-[300px]' : 'max-w-[220px]')}>
              <RascunhoDoPalcoContext.Provider value={palco.componentes}>
              <PalcoPrevia plano={planoDaPrevia} video={video} quadroRef={quadroRef}>
                {transcricao.data && (
                  <LegendaArrastavel
                    palavras={transcricao.data.palavras}
                    short={short}
                    tempoAtualSeg={tempoAtualSeg}
                    aparencia={aparencia}
                    lugar={lugarDaLegenda}
                    movendo={movendo}
                    onArrastando={setArrastandoLegenda}
                    onAplicar={onAplicar}
                  />
                )}
                {!movendo && <CabecalhoArrastavelNoShort palco={palco} quadroRef={quadroRef} />}
                <EditorDePalco
                  slots={planoDaPrevia.slots}
                  ativo={movendo && Boolean(planoNaTela)}
                  onGravar={gravarAjuste}
                  onArrastando={simulacao.simular}
                  onSoltou={simulacao.encerrar}
                />
              </PalcoPrevia>
              </RascunhoDoPalcoContext.Provider>
            </div>
          ) : (
            <SemPalcoAinda leitura={leitura} />
          )}
        </div>
      </div>
    </Modal>
  );
}

export function Secao({
  numero,
  titulo,
  children,
}: {
  numero: number;
  titulo: string;
  children: React.ReactNode;
}) {
  return (
    <section>
      <h3 className="mb-1.5 flex items-center gap-1.5">
        <span className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-poco font-code text-[9.5px] font-bold text-fg-2">
          {numero}
        </span>
        <span className="font-code text-[10.5px] text-fg-2">
          {titulo}
        </span>
      </h3>
      {children}
    </section>
  );
}

/**
 * O mesmo `<video>` do player, espelhado dentro do modal.
 *
 * Um segundo elemento apontando para o mesmo arquivo baixaria o bruto de novo e
 * ficaria fora de sincronia com o player. Aqui o quadro corrente é copiado para
 * um canvas, que é barato e nunca discorda do que o operador está vendo.
 */
function VideoEspelho({ origem }: { origem: React.RefObject<HTMLVideoElement | null> }) {
  const tela = useRef<HTMLCanvasElement>(null);

  // D-547: PAUSAR o player ao abrir o modal.
  //
  // O espelho segue o video ao vivo, entao com o player rodando o quadro
  // escorria enquanto o operador tentava marcar o recorte sobre ele — mirar um
  // retangulo num alvo em movimento. Congelar o espelho sozinho nao serve: ele
  // pararia no instante da montagem, e ao mexer na regua o operador marcaria
  // olhando para outro momento.
  //
  // Pausar a FONTE resolve os dois: o quadro fica parado para marcar, e
  // continua obedecendo a regua quando ele quiser outro instante.
  useEffect(() => {
    origem.current?.pause();
  }, [origem]);

  // Um laço, e não um desenho único: sem ele o espelho congela no quadro que
  // existia quando o modal montou, e o operador marca o recorte olhando para um
  // instante que não é o que ele escolheu na régua.
  useEffect(() => {
    let vivo = true;
    const desenhar = () => {
      if (!vivo) return;
      requestAnimationFrame(desenhar);
      const canvas = tela.current;
      const fonte = origem.current;
      const ctx = canvas?.getContext('2d');
      // `readyState < 2` = nenhum quadro decodificado. Desenhar aqui levanta
      // InvalidStateError em alguns navegadores e pinta lixo nos outros.
      if (!canvas || !ctx || !fonte || fonte.readyState < 2) return;
      if (canvas.width !== fonte.videoWidth) canvas.width = fonte.videoWidth;
      if (canvas.height !== fonte.videoHeight) canvas.height = fonte.videoHeight;
      ctx.drawImage(fonte, 0, 0);
    };
    desenhar();
    return () => {
      vivo = false;
    };
  }, [origem]);

  return <canvas ref={tela} className="absolute inset-0 h-full w-full" />;
}
