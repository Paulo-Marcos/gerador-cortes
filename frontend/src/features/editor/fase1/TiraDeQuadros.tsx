import type { CSSProperties, MouseEvent as ReactMouseEvent } from 'react';
import type { Desvio } from '@/types/models';
import { cn } from '@/lib/utils';
import { ESTILO_DO_TRECHO } from './origemDaBorda';
import {
  quadrosVisiveis,
  tempoNaFaixa,
  veusVisiveis,
  type PlanoDaFaixa,
  type VeuNaTela,
  type VistaDaOnda,
} from './posicoesDaFaixa';

// D-1159 (DIRECAO §7.3): a filmstrip, a tira de quadros acima da onda. Desenho só: as
// posições vêm de `posicoesDaFaixa.ts`, e quem busca o plano e lê a vista da onda é o
// `FaixaDeQuadros`. O véu do que sai é o MESMO da onda (`ESTILO_DO_TRECHO`, a cor da
// categoria por baixo), sem a borda de baixo: emenda com o véu da onda e os dois leem
// como um só. A aparência vai por variável CSS (§9.3).

/** A altura da tira em px; é a classe `h-10`, e a largura do quadro sai dela. */
const ALTURA_DA_TIRA = 40;

const TIRA = 'relative h-10 flex-none cursor-pointer overflow-hidden border-b border-fio bg-painel-solido';
const QUADRO =
  'pointer-events-none absolute inset-y-0 left-[var(--x)] w-[var(--lq)] bg-[image:var(--sprite)] bg-[length:var(--tam)] bg-[position:var(--pos)] bg-no-repeat';
const VEU =
  'pointer-events-none absolute left-[var(--x)] top-[var(--topo)] z-[var(--z)] h-[var(--altura)] w-[var(--w)] bg-[var(--fundo)] [background-image:var(--veu)] [border-left:var(--borda)] [border-right:var(--borda)] [border-top:var(--borda)] [box-shadow:var(--friso)]';
const SOB_AGULHA = 'outline outline-1 -outline-offset-1 outline-aviso';
const AVISO = 'pointer-events-none absolute inset-0 grid place-items-center font-mono text-micro text-fg-3';

export type EstadoDaFaixa = 'carregando' | 'erro' | 'pronta';

interface Props {
  estado: EstadoDaFaixa;
  plano?: PlanoDaFaixa & { largura_quadro: number; altura_quadro: number };
  imagemUrl?: string;
  vista: VistaDaOnda | null;
  audioOffsetSec: number;
  desvios: Desvio[];
  /** O trecho sob a agulha (-1 = nenhum): o contorno `cc-aviso` atravessa a tira também. */
  sobAgulha: number;
  onSeek: (seg: number) => void;
}

const px = (n: number) => `${n}px`;

function geometriaDoVeu(veu: VeuNaTela): CSSProperties {
  const { border, boxShadow, top, height, zIndex, backgroundImage } = ESTILO_DO_TRECHO[veu.classe];
  return {
    '--x': px(veu.esquerda),
    '--w': px(veu.largura),
    '--fundo': veu.cor,
    '--borda': border,
    '--friso': boxShadow,
    '--topo': top,
    '--altura': height,
    '--z': zIndex,
    '--veu': backgroundImage,
  } as CSSProperties;
}

export function TiraDeQuadros({ estado, plano, imagemUrl, vista, audioOffsetSec, desvios, sobAgulha, onSeek }: Props) {
  const larguraDoQuadro = plano ? (ALTURA_DA_TIRA * plano.largura_quadro) / plano.altura_quadro : 0;
  const quadros =
    plano && imagemUrl && vista ? quadrosVisiveis(vista, plano, audioOffsetSec, larguraDoQuadro) : [];
  const veus = vista ? veusVisiveis(vista, desvios, audioOffsetSec) : [];
  const sprite = plano && {
    '--sprite': `url("${imagemUrl}")`,
    '--tam': `${px(plano.quantidade * larguraDoQuadro)} 100%`,
    '--lq': px(larguraDoQuadro),
  };

  function irPara(evento: ReactMouseEvent<HTMLDivElement>) {
    if (!vista) return;
    const x = evento.clientX - evento.currentTarget.getBoundingClientRect().left;
    onSeek(tempoNaFaixa(vista, x, audioOffsetSec));
  }

  // Decorativa para leitor de tela: repete o eixo da onda, e o tempo se navega pelo player.
  return (
    <div aria-hidden="true" data-faixa-de-quadros="" onClick={irPara} className={TIRA} style={(sprite || undefined) as CSSProperties}>
      {quadros.map((quadro) => (
        <span
          key={quadro.chave}
          data-quadro={quadro.indice}
          className={QUADRO}
          style={{ '--x': px(quadro.esquerda), '--pos': `${px(-quadro.indice * larguraDoQuadro)} 0` } as CSSProperties}
        />
      ))}
      {veus.map((veu) => (
        <span
          key={veu.indice}
          data-trecho={veu.classe}
          data-sob-agulha={veu.indice === sobAgulha || undefined}
          className={cn(VEU, veu.indice === sobAgulha && SOB_AGULHA)}
          style={geometriaDoVeu(veu)}
        />
      ))}
      {estado !== 'pronta' && (
        <span className={AVISO}>{estado === 'carregando' ? 'carregando quadros…' : 'quadros indisponíveis'}</span>
      )}
    </div>
  );
}
