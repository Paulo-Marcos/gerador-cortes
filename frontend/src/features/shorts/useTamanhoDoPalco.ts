import { useEffect, useRef } from 'react';
import {
  CANVAS,
  LADO_MINIMO,
  enquadrarRecorte,
  fatorSemDeformar,
  ocupacaoDoPalco,
  redimensionarPalco,
  type Limites,
  type Retangulo,
} from './arrastarSlot';
import type { AtualizarShortBody, PlanoDesenhavel, ShortSugerido } from './shortsApi';

// A seção 3 do modal do palco: o tamanho da janela no quadro do short e, na
// "Pessoa em janela", quanto da live entra nela.

const PESSOA_EM_JANELA = 'pessoa_em_janela';

// 5% por clique. Menos que isso não se vê na prévia e o operador clica dez
// vezes achando que travou; mais que isso pula o tamanho que ele queria.
const PASSO = 1.05;

/**
 * O último valor pedido, até o plano que o contém chegar.
 *
 * Cada clique parte do anterior. O plano vem do servidor: com ele a caminho,
 * dois cliques seguidos partiriam do mesmo tamanho e o segundo se perderia.
 *
 * O plano novo pode ser igual ao anterior, e aí nada muda na tela. Por isso quem
 * troca o tamanho por outro caminho descarta o pedido à mão.
 */
function usePedidoEmVoo<T>({ short, plano, ocupado, falhou }: Quem, noTrecho: unknown) {
  const pedido = useRef<T | null>(null);
  const gravando = useRef(ocupado);
  gravando.current = ocupado;
  // Plano que chega no meio de uma gravação é o do clique anterior.
  useEffect(() => {
    if (!gravando.current) pedido.current = null;
  }, [plano]);
  // O modal fica montado de um trecho para o outro.
  useEffect(() => {
    pedido.current = null;
  }, [short.id]);
  useEffect(() => {
    if (falhou) pedido.current = null;
  }, [falhou]);
  // O Ctrl+Z e a gravação que falhou trocam o valor no trecho sem passar por aqui.
  const valor = JSON.stringify(noTrecho);
  useEffect(() => {
    if (JSON.stringify(pedido.current) !== valor) pedido.current = null;
  }, [valor]);
  return pedido;
}

/** O que o modal precisa saber da consulta que traz o plano. */
export interface LeituraDoPlano {
  isFetching: boolean;
  isError: boolean;
  /** Lê de novo; sem ele, o aviso de falha não oferece o botão. */
  refetch?: () => unknown;
}

interface Quem {
  /** Quem está em edição: o trecho, ou o rascunho do preset montado sobre ele. */
  short: ShortSugerido;
  plano: PlanoDesenhavel | null;
  ocupado: boolean;
  /** A última gravação não entrou: o que ela pedia não vale. */
  falhou: boolean;
}

interface Args extends Quem {
  /** O plano na mão pode ser o de antes da última mudança: o novo está a caminho. */
  relendo?: boolean;
  /** A resolução medida do bruto. */
  fonte: Limites;
  onAplicar: (mudanca: AtualizarShortBody) => void;
}

export function useTamanhoDoPalco({ fonte, relendo = false, onAplicar, ...quem }: Args) {
  const { short, plano } = quem;
  const recortesProprios: Record<string, Retangulo> = short.recortes_palco ?? {};
  const ajustes: Record<string, Retangulo> = short.ajustes_palco ?? {};
  // O que o trecho diz de si já vale; o resto vem do plano, e com o novo a caminho se espera.
  // Só as janelas do plano: o trecho guarda também o ajuste das que o arranjo de agora não usa.
  const slots: Record<string, Retangulo> = Object.fromEntries(
    Object.entries(plano?.slots ?? {}).map(([bloco, doPlano]) => [bloco, (relendo && ajustes[bloco]) || doPlano]),
  );
  const pessoa: Retangulo | undefined = (relendo && recortesProprios.pessoa) || plano?.regioes?.pessoa;
  const janelaPedida = usePedidoEmVoo<Record<string, Retangulo>>(quem, short.ajustes_palco);
  const recortePedido = usePedidoEmVoo<Retangulo>(quem, recortesProprios.pessoa);

  // Os outros arranjos seguem esticando na altura: ali é como se cobre o quadro.
  const emJanela = plano?.arranjo === PESSOA_EM_JANELA;
  const podeCrescer = (blocos: Record<string, Retangulo>, limites: Limites) =>
    Object.values(blocos).every((b) => b.w < limites.largura && b.h < limites.altura);

  const redimensionar = (sentido: 'aumentar' | 'diminuir') => {
    const base = janelaPedida.current ?? slots;
    const fator = sentido === 'aumentar' ? PASSO : 1 / PASSO;
    janelaPedida.current = redimensionarPalco(base, emJanela ? fatorSemDeformar(base, fator) : fator);
    onAplicar({ ajustes_palco: janelaPedida.current });
  };

  const enquadrar = (sentido: 'mais perto' | 'mais longe') => {
    const base = recortePedido.current ?? pessoa;
    if (!base) return;
    recortePedido.current = enquadrarRecorte(base, sentido === 'mais longe' ? PASSO : 1 / PASSO, fonte);
    onAplicar({ recortes_palco: { ...recortesProprios, pessoa: recortePedido.current } });
  };

  /** Toda outra mudança do palco: o próximo clique parte dela, e não do pedido. */
  const aplicar = (mudanca: AtualizarShortBody) => {
    janelaPedida.current = null;
    recortePedido.current = null;
    onAplicar(mudanca);
  };

  const voltarAoHerdado = () => {
    const { pessoa: _, ...outros } = recortesProprios;
    aplicar({ recortes_palco: outros });
  };

  return {
    aplicar,
    esperando: relendo && Object.keys(slots).some((bloco) => !(bloco in ajustes)),
    ocupacao: ocupacaoDoPalco(slots),
    podeAumentar: !emJanela || podeCrescer(slots, CANVAS),
    redimensionar,
    enquadramento:
      emJanela && pessoa
        ? {
            esperando: relendo && !('pessoa' in recortesProprios),
            medido: fonte.largura > 0 && fonte.altura > 0,
            daLive: fonte.largura > 0 ? pessoa.w / fonte.largura : 0,
            podeAproximar: Math.min(pessoa.w, pessoa.h) > LADO_MINIMO,
            podeAfastar: podeCrescer({ pessoa }, fonte),
            proprio: 'pessoa' in recortesProprios,
            enquadrar,
            voltarAoHerdado,
          }
        : null,
  };
}

export type EnquadramentoEmUso = NonNullable<ReturnType<typeof useTamanhoDoPalco>['enquadramento']>;
