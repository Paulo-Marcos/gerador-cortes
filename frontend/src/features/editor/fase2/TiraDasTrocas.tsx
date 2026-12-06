import type { CSSProperties, MouseEvent } from 'react';
import { limitar } from '@/lib/limitar';
import type { CenaRemotion } from '@/types/models';
import { ComOrigensDoPlano } from './CenaComOrigem';
import { ORIGENS, type OrigemNoPlano } from './planoDasCenas';
import { sceneTypeStyle } from './SceneTypeIcon';

// D-1274 (P1, resposta do Paulo: "Cabeçalho + tira fina"): com a linha do tempo recolhida
// fica, sob o cabeçalho, uma tira de poucos pixels que só mostra onde cada cena começa e
// termina, e onde está a agulha. Na mesma régua das pistas (começa nos 85 px do rótulo).
// Clicar nela leva a agulha ao ponto, como no fundo das pistas. Só existe na edição (a Revisão
// final não recolhe), e lá sempre se pode navegar. Na Pós a cor é a da origem, como no bloco
// da pista: recolher não pode trocar as cores das mesmas cenas.

interface Props {
  cenas: CenaRemotion[];
  /** Com ele (a Pós), pinta pela origem no plano; sem ele, pelo tipo da cena. */
  corteId?: string;
  duracao: number;
  /** A posição da agulha, de 0 a 1. */
  fracaoDaAgulha: number;
  onSeek: (seg: number) => void;
}

/** A geometria e a cor do trecho da cena, em variáveis CSS. */
function trecho(cena: CenaRemotion, duracao: number, origem: OrigemNoPlano | undefined): CSSProperties {
  const esquerda = limitar((cena.inicio / duracao) * 100, 0, 100);
  const largura = Math.max(0.5, ((cena.fim - cena.inicio) / duracao) * 100);
  const cor = origem ? ORIGENS[origem].border : sceneTypeStyle(cena.tipo).border;
  return { '--l': `${esquerda}%`, '--w': `${largura}%`, '--cor': cor } as CSSProperties;
}

type CliqueNaTira = Pick<MouseEvent, 'clientX'> & { currentTarget: Pick<Element, 'getBoundingClientRect'> };

/** O clique na tira leva a agulha ao segundo do ponto clicado. */
export function aoClicarNaTira(onSeek: (seg: number) => void, duracao: number) {
  return (event: CliqueNaTira) => {
    const caixa = event.currentTarget.getBoundingClientRect();
    if (caixa.width <= 0) return;
    onSeek(limitar((event.clientX - caixa.left) / caixa.width, 0, 1) * duracao);
  };
}

export function TiraDasTrocas({ cenas, corteId, duracao, fracaoDaAgulha, onSeek }: Props) {
  return (
    <div className="px-3 pb-2.5 pl-[97px] pt-2">
      <div
        data-testid="tira-das-trocas"
        aria-hidden
        onClick={aoClicarNaTira(onSeek, duracao)}
        className="relative h-1.5 cursor-pointer overflow-hidden rounded-pilula bg-poco"
      >
        <ComOrigensDoPlano corteId={corteId} cenas={cenas}>
          {(origens) =>
            cenas.map((cena, idx) => (
              <span
                key={`troca-${idx}-${cena.inicio}`}
                data-testid="troca-de-cena"
                style={trecho(cena, duracao, origens?.[idx])}
                className="absolute inset-y-0 left-[var(--l)] w-[var(--w)] rounded-pilula bg-[var(--cor)]"
              />
            ))
          }
        </ComOrigensDoPlano>
        <span
          data-testid="agulha-da-tira"
          style={{ '--x': `${fracaoDaAgulha * 100}%` } as CSSProperties}
          className="absolute inset-y-0 left-[var(--x)] w-0.5 -translate-x-1/2 bg-fg"
        />
      </div>
    </div>
  );
}
