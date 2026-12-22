import type { CSSProperties } from 'react';
import { BORDA_DE_DENTRO } from './contornoDeDentro';
import { TOKEN_DA_ONDA, type EstadoDaOnda } from './ondaPorEstado';
import { ESTILO_DO_TRECHO, ROTULO_DO_TRECHO, type ClasseDoTrecho } from './origemDaBorda';
import { tomDoTrecho } from './trechoBadge';

// D-1091 (E3 da D-1082): a legenda da linha do tempo, com os quatro casos.
// D-1150 (E-069 H-17, DIRECAO §3.3 e §7.3): a linguagem passou a ser ACESO × APAGADO.
// O que fica é aceso; o que sai leva o véu (liso desde a D-1272); a origem vai pelo
// contorno (cheio = ajustado por você) e o "dentro de outro" pela altura. A decisão do
// Paulo de 09/11 (opção A) continua: por baixo do véu, o tom é a cor da categoria (D-515).
// O quadradinho de cada caso usa o mesmo estilo que pinta a onda (ESTILO_DO_TRECHO),
// entregue por variável CSS (DIRECAO §9.3: sem `style` de aparência), e traz um pedaço de onda
// na cor daquele estado (TOKEN_DA_ONDA), a mesma que o canvas pinta.

const CLASSES: ClasseDoTrecho[] = ['ia', 'voce', 'dentro'];

/** O que aparece na onda em cada caso, antes do que ele significa. */
export const NA_TELA: Record<ClasseDoTrecho, string> = {
  ia: 'véu',
  voce: 'véu com contorno cheio',
  dentro: 'faixa mais baixa',
};

// Neutro de propósito: na onda o tom do véu é a cor da categoria do trecho.
const TOM_NEUTRO = tomDoTrecho('var(--cc-fg-2)');

const QUADRO =
  'relative inline-flex h-4 w-7 flex-none items-center justify-center gap-px overflow-hidden rounded-[2px] border border-fio-2 bg-poco';

/** As alturas das barras do pedaço de onda: só desenho, iguais em todos os casos. */
const BARRAS = ['h-1', 'h-2.5', 'h-1.5', 'h-3', 'h-2', 'h-1'];

interface Props {
  /** A cor do corte na onda: o que fica. */
  corDoCorte: string;
}

export function LegendaDaTimeline({ corDoCorte }: Props) {
  return (
    <ul
      aria-label="Legenda da linha do tempo"
      className="mt-2 flex flex-none flex-wrap gap-x-4 gap-y-1 text-micro text-fg-2"
    >
      <li className="flex items-center gap-1.5">
        <span aria-hidden="true" className={QUADRO}>
          <Fundo cor={corDoCorte} />
          <PedacoDeOnda estado="fica" />
        </span>
        <span>
          <strong className="font-semibold text-fg">fica</strong>, aceso
        </span>
      </li>
      {CLASSES.map((classe) => (
        <li key={classe} data-legenda={classe} className="flex items-center gap-1.5">
          <Quadradinho classe={classe} corDoCorte={corDoCorte} />
          <span>
            <strong className="font-semibold text-fg">{NA_TELA[classe]}</strong>
            {` · ${ROTULO_DO_TRECHO[classe]}`}
          </span>
        </li>
      ))}
      <li data-legenda="fora" className="flex items-center gap-1.5">
        <span aria-hidden="true" className={QUADRO}>
          <PedacoDeOnda estado="fora" />
        </span>
        <span>
          <strong className="font-semibold text-fg">apagado, sem faixa</strong>
          {' · fora do corte'}
        </span>
      </li>
      {/* Em janela baixa a legenda fica em duas linhas: a terceira tirava da tela a faixa
          "O bruto vai ter", porque o painel já está no teto (pisoDaLinhaDoTempo). */}
      <li className="flex items-center gap-1.5 [@media(max-height:850px)]:sr-only">
        o tom por baixo do véu é a cor da categoria
      </li>
    </ul>
  );
}

/** O fundo do corte, por baixo de tudo, como na faixa. */
function Fundo({ cor }: { cor: string }) {
  return <span className="absolute inset-0 bg-[var(--fundo)]" style={{ '--fundo': cor } as CSSProperties} />;
}

function PedacoDeOnda({ estado }: { estado: EstadoDaOnda }) {
  const cor = { '--onda': `var(${TOKEN_DA_ONDA[estado]})` } as CSSProperties;
  return (
    <span data-onda={estado} className="relative flex items-center gap-px" style={cor}>
      {BARRAS.map((altura, i) => (
        <span key={i} className={`w-0.5 bg-[var(--onda)] ${altura}`} />
      ))}
    </span>
  );
}

function Quadradinho({ classe, corDoCorte }: { classe: ClasseDoTrecho; corDoCorte: string }) {
  // O de dentro aparece como faixa dentro de um trecho, e a onda segue na cor desse trecho.
  return (
    <span aria-hidden="true" className={QUADRO}>
      <Fundo cor={corDoCorte} />
      {classe === 'dentro' && <FaixaDoTrecho classe="ia" />}
      <FaixaDoTrecho classe={classe} />
      <PedacoDeOnda estado={classe === 'dentro' ? 'ia' : classe} />
      {classe === 'dentro' && <ContornoDeDentro />}
    </span>
  );
}

/** A faixa mais baixa aparece pelo contorno, que passa na frente da onda. */
function ContornoDeDentro() {
  const { top, height } = ESTILO_DO_TRECHO.dentro;
  const geometria = { '--topo': top, '--altura': height, '--borda': BORDA_DE_DENTRO } as CSSProperties;
  return (
    <span
      className="absolute inset-x-1 top-[var(--topo)] box-border h-[var(--altura)] [border:var(--borda)]"
      style={geometria}
    />
  );
}

function FaixaDoTrecho({ classe }: { classe: ClasseDoTrecho }) {
  const { border, boxShadow, top, height, backgroundImage } = ESTILO_DO_TRECHO[classe];
  const geometria = {
    '--tom': TOM_NEUTRO,
    '--borda': border,
    '--friso': boxShadow,
    '--topo': top,
    '--altura': height,
    '--veu': backgroundImage,
  } as CSSProperties;
  return (
    <span
      className="absolute inset-x-0 top-[var(--topo)] box-border h-[var(--altura)] rounded-[1px] bg-[color:var(--tom)] bg-[image:var(--veu)] [border:var(--borda)] [box-shadow:var(--friso)]"
      style={geometria}
    />
  );
}
