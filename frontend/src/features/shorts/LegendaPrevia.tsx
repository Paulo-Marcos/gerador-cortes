import { useMemo, useRef, useState, type ComponentProps, type PointerEvent as ReactPointerEvent } from 'react';
import { usePalcoParaPrevia } from '@/features/channels/useChannels';
import { lugarArrastado, lugarEfetivo, paginaEm, paginasDoTrecho } from './previaLegenda';
import { ParagrafoNaFonte } from './ParagrafoNaFonte';
import { comOffsets, noShort, type Segmento } from './segmentosDoShort';
import type { LugarDaLegenda } from './previaLegenda';
import type { PalavraTranscrita } from './shortsApi';
import { SOMBRAS_DA_LEGENDA, type EstiloDaLegenda } from '@video-renderer/public-api';

// D-479: a legenda desenhada por cima do player, como sairá no arquivo.
//
// Fica DENTRO da janela 9:16 (o componente é posicionado pelo pai sobre ela),
// e não sobre o quadro 16:9 inteiro: no arquivo final a legenda vive no
// vertical, e mostrá-la centrada no horizontal seria prometer um enquadramento
// que o render não entrega.
//
// O estilo imita `LegendaShort.tsx` do renderer — contorno em vez de caixa
// (caixa esconde o vídeo, e o vídeo é o que segura o dedo), realce na palavra
// corrente, dentro da safe zone. É imitação declarada, não coincidência: a
// prévia serve para julgar legibilidade e quebra de linha, e as duas dependem
// disso. A QUEBRA em si não é imitada — vem da mesma função do render.

// D-605: a LARGURA saiu daqui e virou `LARGURA_PADRAO` em `previaLegenda.ts`,
// ao lado do resto do lugar. A razão da D-568 continua valendo e mora lá: 80%
// deixa 10% de cada lado, porque no 9:16 o texto colado na borda é o primeiro a
// ser cortado pela moldura de qualquer player — e a legenda é o conteúdo.

// D-563: as cores oferecidas para a palavra corrente.
//
// O catálogo é de APRESENTAÇÃO — o que se grava no short é o hex, não a chave.
// Assim o renderer não precisa conhecer esta lista: ele recebe a cor pronta.
// Uma chave obrigaria os dois lados a manterem a mesma tabela, e a D-558 já
// mostrou o preço disso (o `StageChrome` do frontend ficou anos com o quadro do
// horizontal cravado enquanto o do renderer aprendia a receber o dele).
//
// As duas primeiras vêm da identidade do canal: o azul do HUD é o realce de
// hoje, e o verde é o dos brackets do palco. O verde-escuro é o que o operador
// pediu para combinar com o fundo — fica na lista mesmo sendo o mais arriscado
// sobre vídeo claro, porque é ele quem julga isso olhando.
export const CORES_DA_LEGENDA: readonly { hex: string; nome: string }[] = [
  { hex: '#9bcfe3', nome: 'azul do HUD (padrão)' },
  { hex: '#6aaa84', nome: 'verde do palco' },
  { hex: '#2f5f43', nome: 'verde escuro' },
  { hex: '#facc15', nome: 'amarelo' },
  { hex: '#ff8a3d', nome: 'laranja' },
  { hex: '#ff5a72', nome: 'rosa' },
  { hex: '#c9a4ff', nome: 'lilás' },
  { hex: '#ffffff', nome: 'branco (sem realce)' },
];

// D-563: as fontes oferecidas para a legenda.
//
// Mesma regra das cores: o que se grava e o VALOR — aqui o nome da familia
// ("Anton") — e nao uma chave que os dois lados teriam de traduzir. O renderer
// carrega exatamente estas familias e usa o nome como veio; o navegador as
// recebe pelo `<link>` do `index.html`.
//
// Sao as que o formato pede: peso alto e desenho estreito, que e o que cabe em
// 4 a 7 palavras por pagina sem quebrar linha no meio de uma ideia. Anton e
// Bebas Neue so tem o peso 400, e tudo bem — as duas ja nascem pesadas, e o
// engrossamento sintetico sai igual nos dois lados porque os dois sao Chromium.
//
// ATENCAO ao acrescentar uma: ela precisa entrar em TRES lugares — aqui, no
// `<link>` do `index.html` e nos `loadFont` do `LegendaShort.tsx`. Faltando o
// do renderer, a previa mostra a fonte nova e o arquivo sai com a padrao.
export const FONTES_DA_LEGENDA: readonly { familia: string; nome: string }[] = [
  { familia: '', nome: 'a do canal (padrão)' },
  { familia: 'Anton', nome: 'Anton — estreita e pesada' },
  { familia: 'Bebas Neue', nome: 'Bebas Neue — alta e condensada' },
  { familia: 'Montserrat', nome: 'Montserrat — larga e redonda' },
  { familia: 'Poppins', nome: 'Poppins — geométrica' },
  { familia: 'Oswald', nome: 'Oswald — condensada clássica' },
];

interface Props {
  palavras: PalavraTranscrita[];
  /** Bordas do short, na timeline do bruto. */
  inicioSeg: number;
  fimSeg: number;
  /** Onde o player está, na timeline do bruto. */
  tempoAtualSeg: number;
  /** D-563: hex da palavra corrente. Vazio = o acento do canal. */
  cor?: string;
  /** D-563: família da fonte. Vazio = a do canal. */
  fonte?: string;
  /**
   * D-604: a colagem do short, quando há. Ausente/vazia = a janela única.
   *
   * Com colagem, duas coisas mudam: as palavras são recortadas por SEGMENTO (sem
   * isto a prévia leria a fala do buraco) e o tempo do player é traduzido pelo
   * mapa dos segmentos em vez de uma subtração.
   */
  segmentos?: Segmento[];
  /** D-605: onde a caixa senta, já com a herança resolvida por quem chama. */
  lugar?: LugarDaLegenda;
  /**
   * D-605: quando existe, a legenda vira arrastável.
   *
   * A prévia sempre foi só um espelho, e transformá-la em controle é a mesma
   * decisão que a `GanchoPrevia` tomou na D-600: a pergunta "esta legenda está em
   * cima da cara de alguém?" só se responde OLHANDO o quadro, e um campo numérico
   * ao lado obrigaria o operador a traduzir o que vê em dois números e de volta.
   *
   * Continua opcional: sem `onMover`, esta é a mesma prévia passiva de antes — é
   * ela que desenha no card e no player, onde arrastar sem querer seria uma
   * edição silenciosa.
   */
  onMover?: (lugar: LugarDaLegenda) => void;
  /**
   * D-605: o lugar FINAL, uma vez por gesto — é este que vai ao banco.
   *
   * Separado do `onMover` de propósito, e pela mesma razão que o `EditorDePalco`
   * separa `onArrastando` de `onGravar`: um PATCH por `pointermove` seriam
   * dezenas de requisições num arraste de dois segundos, e a última a responder
   * nem sempre é a última a ser enviada — o short acabaria gravado numa posição
   * pela qual o ponteiro só passou.
   */
  onSoltar?: (lugar: LugarDaLegenda) => void;
  /** D-913: contorno (o de sempre) ou só sombra — a mesma sombra do render. */
  estilo?: EstiloDaLegenda;
}

/** Até aqui é a mão tremendo no clique, e não um arraste. */
const FOLGA_DO_CLIQUE_PX = 3;

export function LegendaPrevia({
  palavras,
  inicioSeg,
  fimSeg,
  tempoAtualSeg,
  cor = '',
  fonte = '',
  segmentos,
  lugar,
  onMover,
  onSoltar,
  estilo = 'contorno',
}: Props) {
  const quadro = useRef<HTMLDivElement>(null);
  const [arrastando, setArrastando] = useState(false);
  // D-604: a colagem, se houver, virada em janelas com offset. `useMemo` porque
  // ela entra na dependência das páginas — recriar o array a cada render faria a
  // legenda ser reagrupada em toda passada do player.
  const janelas = useMemo(
    () =>
      comOffsets({ segmentos, inicio_seg: inicioSeg, fim_seg: fimSeg }).map(
        ({ segmento, offsetSeg }) => ({
          inicio: segmento.inicio_seg,
          fim: segmento.fim_seg,
          offset: offsetSeg,
        }),
      ),
    [segmentos, inicioSeg, fimSeg],
  );

  const paginas = useMemo(
    () => paginasDoTrecho(palavras, inicioSeg, fimSeg, janelas),
    [palavras, inicioSeg, fimSeg, janelas],
  );

  // O tempo do player corre na timeline do BRUTO; as páginas nascem rebaseadas
  // ao zero do short. Sem esta tradução a legenda apareceria minutos adiante
  // — o mesmo erro que a `transcricao_final` já resolveu no corte.
  //
  // D-604: e a tradução deixou de ser uma subtração. Num short colado, o instante
  // do bruto que o player mostra pode cair no SEGUNDO pedaço, e `- inicioSeg`
  // apontaria para o lugar errado da legenda. `null` = o player está no buraco,
  // material que o short não tem — e aí não há legenda a mostrar.
  const noTempoDoShort = noShort(tempoAtualSeg, {
    segmentos,
    inicio_seg: inicioSeg,
    fim_seg: fimSeg,
  });
  const pagina = noTempoDoShort === null ? null : paginaEm(paginas, noTempoDoShort);
  const onde = lugar ?? lugarEfetivo(null, null);

  // O arraste converte pixels do ponteiro em % do QUADRO, e é por isso que ele
  // funciona igual numa janela de 220px e numa de 600px: o que se grava é a
  // proporção, que é a mesma coisa que o render de 1080x1920 vai ler.
  const iniciarArraste = (evento: ReactPointerEvent<HTMLDivElement>) => {
    const caixa = quadro.current?.getBoundingClientRect();
    if (!onMover || !caixa || caixa.width <= 0 || caixa.height <= 0) return;
    evento.preventDefault();
    evento.currentTarget.setPointerCapture(evento.pointerId);
    setArrastando(true);

    const partida = { x: evento.clientX, y: evento.clientY };
    const inicial = onde;
    // `null` = não saiu do lugar. Clicar não é mover: gravar o lugar herdado como se
    // fosse do trecho o tirava do padrão do corte sem ninguém ter mexido em nada.
    let ultimo: LugarDaLegenda | null = null;

    const mover = (e: PointerEvent) => {
      const [dx, dy] = [e.clientX - partida.x, e.clientY - partida.y];
      if (!ultimo && Math.hypot(dx, dy) < FOLGA_DO_CLIQUE_PX) return;
      ultimo = lugarArrastado(inicial, (dx / caixa.width) * 100, (dy / caixa.height) * 100);
      onMover(ultimo);
    };
    const soltar = () => {
      setArrastando(false);
      window.removeEventListener('pointermove', mover);
      window.removeEventListener('pointerup', soltar);
      if (ultimo) onSoltar?.(ultimo);
    };
    window.addEventListener('pointermove', mover);
    window.addEventListener('pointerup', soltar);
  };

  // Sem página não há legenda — MENOS quando se está posicionando: some com ela
  // no primeiro silêncio da fala e o operador perde a caixa da mão no meio do
  // gesto. Em modo arraste sobra o contorno, que é o que ele está mirando.
  if (!pagina && !onMover) return null;

  return (
    <div ref={quadro} className="pointer-events-none absolute inset-0" aria-hidden>
      <div
        onPointerDown={onMover ? iniciarArraste : undefined}
        className={
          onMover
            ? // A borda tracejada só aparece onde o arraste existe: ela é a única
              // pista de que a caixa se move, e num card passivo seria um convite
              // a um gesto que não acontece.
              'pointer-events-auto absolute select-none rounded-[6px] text-center outline-dashed outline-1 outline-offset-4 ' +
              (arrastando
                ? 'cursor-grabbing outline-iris'
                : 'cursor-grab outline-white/30 hover:outline-iris')
            : 'absolute text-center'
        }
        style={{
          // D-605: `x` é o centro e `y` é a BASE — daí o `bottom` sair de
          // `100 - y`, que é a mesma conta do `LegendaShort.tsx` do renderer.
          left: `${onde.x}%`,
          bottom: `${100 - onde.y}%`,
          width: `${onde.largura}%`,
          transform: 'translateX(-50%)',
          touchAction: onMover ? 'none' : undefined,
          // Num silêncio a caixa fica vazia; sem altura mínima ela não teria onde
          // ser agarrada.
          minHeight: pagina ? undefined : '8%',
        }}
      >
        <ParagrafoNaFonte
          // D-568: `7.47cqw` é o tamanho do ARQUIVO, convertido.
          //
          // O render usa `height * 0.042` — 81px num quadro de 1920 de altura,
          // que são 7,47% dos 1080 de largura. A prévia usava 2,6cqw e um teto
          // de 26px: mostrava a legenda a 4,6% do quadro, quase três vezes menor
          // que a que ia sair. O operador aprovava um texto que cabia e recebia
          // outro que não cabia — "fica muito grande, às vezes até some".
          //
          // A `GanchoPrevia` já fazia essa conta certa (8.89cqw = 0,05 × 16/9);
          // a legenda é que ficou para trás desde a D-479.
          className="font-display text-[clamp(9px,7.47cqw,96px)] font-extrabold leading-[1.18] tracking-[-0.01em]"
          style={{
            // D-605: a largura passou a ser da CAIXA (a div de fora) — é ela que
            // se arrasta e se mede.
            width: '100%',
            // Palavra longa QUEBRA em vez de furar a caixa. Sem isto ela passava
            // por fora do quadro e sumia recortada — o "some" do relato.
            overflowWrap: 'break-word',
            // Vazio cai na `font-display` da classe, que e a do canal.
            fontFamily: fonte || undefined,
            textShadow: SOMBRAS_DA_LEGENDA[estilo],
          }}
        >
          {/* `pagina` pode ser nula em modo arraste: no silêncio da fala fica só
              a caixa, que é o que o operador está posicionando. */}
          {pagina?.tokens.map((token, indice) => {
            // O mesmo instante que escolheu a página: vale também na colagem.
            const corrente = estaSendoDita(token, noTempoDoShort);
            return (
              <span
                key={`${token.deSeg}-${indice}`}
                style={{
                  whiteSpace: 'pre',
                  color: corrente ? cor || 'var(--cc-iris)' : '#ffffff',
                }}
              >
                {token.texto}
              </span>
            );
          })}
        </ParagrafoNaFonte>
      </div>
    </div>
  );
}

function estaSendoDita(token: { deSeg: number; ateSeg: number }, noShortSeg: number | null): boolean {
  return noShortSeg !== null && noShortSeg >= token.deSeg && noShortSeg < token.ateSeg;
}

/**
 * D-913: a prévia da legenda no estilo que o CANAL escolheu (contorno ou só
 * sombra), como o render desenha. Quem chama passa o resto, igual à
 * `LegendaPrevia` — que continua sem depender do canal e testável sozinha.
 */
export function LegendaDoCanal(props: Omit<ComponentProps<typeof LegendaPrevia>, 'estilo'>) {
  const { estilo_da_legenda } = usePalcoParaPrevia();
  return <LegendaPrevia {...props} estilo={estilo_da_legenda} />;
}
