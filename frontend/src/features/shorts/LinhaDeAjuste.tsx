import { Button } from '@/components/ui/button';
import { useLayoutPresetsDoEstilo } from '@/features/channels/palcoDoEscopo';
import type { PalcoShortPreset } from '@/types/presets';
import { temPalcoProprio } from './aplicarPalco';
import { temColagem } from './segmentosDoShort';
import { DO_NIVEL, palcoQueVale } from './leiturasDosPadroes';
import type { PalcoPadrao, ShortSugerido } from './shortsApi';
import { RostoNoTrecho } from './RostoNoTrecho';
import { Icon } from '@/upgrade/Icon';

// D-542: dois assuntos no painel do candidato, e não seis.
//
// A D-492 já tinha juntado os refinos num bloco recolhido, e ainda assim o
// operador leu "muito misturado": bordas, enquadramento, recortes, moldura e
// arranjo empilhados, cinco perguntas com o mesmo peso visual e nenhuma pista
// de qual delas ele precisava agora.
//
// O problema não era a quantidade de controles — era a ausência de HIERARQUIA.
// Três daqueles cinco (enquadramento fino, moldura, arranjo) são decisões de
// COMO A TELA MONTA, e já existia um lugar para elas: o modal do palco, onde
// aparecem com prévia ao lado e na ordem em que uma depende da outra.
//
// Aqui ficam os dois assuntos que são deste trecho e de mais nada:
//
//   BORDAS  onde ele começa e termina
//   PALCO   qual preset, e a porta para ajustar o resto
//
// O "pelo rosto" fica de fora do modal por frequência, não por categoria: é um
// clique que resolve o caso comum (uma pessoa falando de frente), e mandá-lo
// para dentro do modal cobraria dois cliques e um contexto por algo que
// costuma ser a primeira coisa que se faz.

interface Props {
  short: ShortSugerido;
  ocupado: boolean;
  onBorda: (campo: 'inicio_seg' | 'fim_seg') => void;
  /** RN-62: com palco, liga ou desliga o "acompanhar o rosto". */
  onAcompanharRosto: (ligado: boolean) => void;
  /** D-477: sem palco, acha o rosto no trecho e centra a janela nele. */
  onEnquadrarPeloRosto: () => void;
  enquadrando: boolean;
  /** O veredito da ultima deteccao — inclusive "nao achei", que e resposta. */
  vereditoDoRosto: string;
  /** D-552: aplica um preset de PALCO — copia os valores e marca a origem. */
  onPalco: (presetId: string, payload: PalcoShortPreset | null) => void;
  /** Apaga o palco próprio do trecho: ele volta a seguir o padrão do corte. */
  onSeguirPadrao: () => void;
  /** O palco que o corte escolheu ou herda; é o que o trecho sem palco próprio segue. */
  palcoDoCorte: PalcoPadrao | undefined;
  /** Abre o modal do palco JÁ neste candidato. */
  onDefinirPalco: () => void;
}

// Não é id de preset: é "sem palco próprio". Uma string que nenhum uuid repete.
const VALOR_DO_PADRAO = '__padrao_do_corte__';

export function LinhaDeAjuste({
  short,
  ocupado,
  onBorda,
  onAcompanharRosto,
  onEnquadrarPeloRosto,
  enquadrando,
  vereditoDoRosto,
  onPalco,
  onSeguirPadrao,
  palcoDoCorte,
  onDefinirPalco,
}: Props) {
  const seguePadrao = !temPalcoProprio(short);
  const padrao = palcoQueVale(palcoDoCorte);

  // D-552: os presets de PALCO — os que o operador cria em "Definir palco".
  //
  // Antes este select listava os presets de RECORTE do canal (os que trazem
  // regiões, vindos de /canais). São outra coisa: o preset que ele acabava de
  // criar nunca aparecia aqui, e "está selecionado" não existia como conceito
  // porque aplicar um palco COPIA valores em vez de gravar um ponteiro.
  //
  // Agora o short guarda de qual preset os valores vieram, e este select mostra
  // isso. Os presets de recorte foram para dentro do modal, que é onde se
  // define de onde vem cada janela.
  const presets = useLayoutPresetsDoEstilo({ tipo: 'palco_short' });

  return (
    <div
      className="space-y-2.5 border-y border-fio bg-poco p-3"
      onClick={(e) => e.stopPropagation()}
      role="group"
      aria-label="Ajustes do candidato"
    >
      {/* D-608: num short colado as bordas são as de CADA segmento, e moram na
          lista de segmentos logo abaixo. Estes dois botões moveriam o envelope,
          que o backend recusa com razão — deixá-los aqui seria oferecer um
          gesto que sempre responde erro. */}
      {!temColagem(short) && (
        <Grupo rotulo="bordas" dica="Usa o instante em que o player está agora">
          <Button variant="secundario" size="pq" disabled={ocupado} onClick={() => onBorda('inicio_seg')}>
            início aqui
          </Button>
          <Button variant="secundario" size="pq" disabled={ocupado} onClick={() => onBorda('fim_seg')}>
            fim aqui
          </Button>
        </Grupo>
      )}

      {/* D-498: o preset DESTE short. Numa live longa a cena do OBS muda ao
          longo do tempo, então o trecho pode precisar de regiões diferentes das
          do resto do corte. Vazio herda o do corte, que segue sendo o default. */}
      <Grupo rotulo="palco" dica="Um palco salvo, ou o que este trecho tem hoje.">
        <select name="palco_short_preset"
          aria-label="Palco deste short"
          value={seguePadrao ? VALOR_DO_PADRAO : short.palco_short_preset}
          disabled={ocupado}
          onChange={(e) => {
            if (e.target.value === VALOR_DO_PADRAO) {
              onSeguirPadrao();
              return;
            }
            const escolhido = (presets.data ?? []).find((p) => p.id === e.target.value);
            onPalco(
              e.target.value,
              escolhido ? (escolhido.payload as unknown as PalcoShortPreset) : null,
            );
          }}
          className="h-7 max-w-[190px] rounded-campo border border-fio-2 bg-painel-solido px-2 text-micro outline-none focus-visible:ring-2 focus-visible:ring-foco disabled:opacity-50"
        >
          {/* O trecho que ninguém tocou SEGUE o padrão — e escolher esta
              opção num customizado o devolve a ele. Sem padrão no corte, o
              que ele segue é o automático. */}
          <option value={VALOR_DO_PADRAO}>
            {padrao.origem ? `padrão ${DO_NIVEL[padrao.origem]} · ${padrao.nome}` : 'automático'}
          </option>
          {/* "ajustado à mão" só existe quando é verdade: há palco próprio e
              nenhum preset o descreve. */}
          {!seguePadrao && !short.palco_short_preset && (
            <option value="">ajustado à mão</option>
          )}
          {(presets.data ?? []).map((preset) => (
            <option key={preset.id} value={preset.id}>
              {preset.nome}
            </option>
          ))}
        </select>

        <Button
          size="pq"
          variant="secundario"
          disabled={ocupado}
          onClick={onDefinirPalco}
          title="Como a tela monta, o enquadramento, de onde vem cada janela, o fundo, a moldura e os presets"
        >
          <Icon name="sliders-horizontal" />
          Definir palco
        </Button>

        {/* Só depois de carregar: enquanto a lista não chega, `data` é
            vazio e o aviso piscava mesmo com presets salvos. */}
        {presets.isSuccess && presets.data.length === 0 && (
          <span className="text-micro text-fg-2">
            nenhum palco salvo — monte um em Definir palco
          </span>
        )}
      </Grupo>

      {/* Dois gestos, e só um age de cada vez: com palco, a janela da câmera
          acompanha o rosto (RN-62); sem palco, o botão centra o 9:16 no quadro
          cru (D-477). Mostrar o que não age ensinaria uma mecânica errada, que
          é o que a D-558 tirou do modal do palco.

          O componente lê o PLANO do trecho para saber qual dos dois é, e traz a
          frase do resultado: "não achei" precisa de texto tanto quanto "achei",
          senão um clique sem efeito visível parece um botão quebrado. */}
      <Grupo rotulo="rosto" dica="Procura quem fala neste trecho e centra a janela nele">
        <RostoNoTrecho
          short={short}
          ocupado={ocupado}
          onAcompanhar={onAcompanharRosto}
          onEnquadrar={onEnquadrarPeloRosto}
          enquadrando={enquadrando}
          veredito={vereditoDoRosto}
        />
      </Grupo>
    </div>
  );
}

/** Uma linha rotulada. O rótulo à esquerda dá o eixo de leitura da coluna. */
function Grupo({
  rotulo,
  dica,
  children,
}: {
  rotulo: string;
  dica: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center gap-1.5" title={dica}>
      <span className="w-[74px] shrink-0 font-code text-micro text-fg-2">
        {rotulo}
      </span>
      {children}
    </div>
  );
}
