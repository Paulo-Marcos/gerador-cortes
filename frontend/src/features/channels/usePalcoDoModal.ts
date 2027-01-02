import { useContext, useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { MarcasDoCorteContext } from '@/shared/palco/marcasDoCorte';
import type { PalcoComponentes, PalcoComponentesEdicao, TipoDoPalco } from './api/canais';
import { componentesDoRascunho } from './EdicaoDoPalco';
import { edicaoDe, rascunhoDe, type RascunhoDoPalco } from './PalcoComponentesSection';
import { useGravarPalcoDoEscopo, usePalcoDoEscopo, type AlvoDoEstilo } from './palcoDoEscopo';
import { useGravarPalco, usePalcoDoCanalAtivo } from './useChannels';

// D-923: o palco do tipo (horizontal ou short) em rascunho dentro dos modais
// de posição. Fora de `palcoDoEscopo.tsx` para a rota não carregar o
// formulário do palco junto com a casca. D-938: no alvo `canal` (o modal
// aberto pela tela de Canais) o rascunho é o palco do próprio canal.

/** O modo do preset do horizontal; o do short não tem modo. */
type ModoDoPreset = 'full' | 'compartilhada';

/**
 * Os cards que o preset leva. D-985: no Compartilhado os cards sentam na zona
 * do layout, então a posição e a caixa deles no vídeo cheio não são do preset —
 * levá-las desarrumava os cortes em Full do mesmo nível. Fica só o que se esconde.
 */
function cardsDoPresetNoModo(cards: Partial<PalcoComponentes['cards']> | undefined, modo?: ModoDoPreset) {
  if (modo !== 'compartilhada' || !cards) return cards;
  return cards.ocultos ? { ocultos: cards.ocultos } : undefined;
}

/** O preset traz palco? O antigo não traz, e aplicá-lo não depende da leitura do palco. */
export function temPalco(palco: unknown): palco is Partial<PalcoComponentes> {
  return Boolean(palco) && typeof palco === 'object';
}

/** O palco do preset por cima do que vale agora (o preset antigo, sem palco, não muda nada). */
function comPalcoDoPreset(efetivo: PalcoComponentes, p: unknown, modo?: ModoDoPreset): PalcoComponentes {
  if (!temPalco(p)) return efetivo;
  return {
    ...efetivo,
    ...p,
    cabecalho: { ...efetivo.cabecalho, ...p.cabecalho },
    placa: { ...efetivo.placa, ...p.placa },
    cards: { ...efetivo.cards, ...cardsDoPresetNoModo(p.cards, modo) },
  };
}

/**
 * O palco do tipo em rascunho dentro de um modal: começa no que vale para o
 * corte (ou o projeto) e só grava ali no "Aplicar" do modal — Cancelar não
 * muda nada. O canal só muda no alvo `canal`.
 */
export function usePalcoDoModal({
  tipo,
  projetoId,
  corteId,
  alvo,
  aberto,
}: {
  tipo: TipoDoPalco;
  projetoId: string | undefined;
  corteId?: string;
  alvo: AlvoDoEstilo;
  aberto: boolean;
}) {
  // D-981: o palco do padrão global é o do canal. O preset aplicado ali grava
  // os cards no canal; antes só a geometria ia para o global e os cards do
  // preset sumiam, com o selo do preset dizendo que ele estava em uso.
  const doCanal = alvo === 'canal' || alvo === 'global';
  const leitura = usePalcoDoEscopo(tipo, doCanal ? undefined : projetoId, alvo === 'corte' ? corteId : undefined);
  const vigente = leitura.data;
  const doPalcoDoCanal = usePalcoDoCanalAtivo().data;
  const gravar = useGravarPalcoDoEscopo();
  const gravarNoCanal = useGravarNoCanal();
  const [rascunho, setRascunho] = useState<RascunhoDoPalco | null>(null);
  // O estilo do último rascunho desta abertura; `null` = ainda não houve nenhum.
  const [ultimoEstilo, setUltimoEstilo] = useState<RascunhoDoPalco['estilo'] | null>(null);
  const efetivo = doCanal ? doPalcoDoCanal : vigente?.efetivo;
  // D-1343: a cor do limpo é do corte em foco, não do palco em rascunho.
  const marcas = useContext(MarcasDoCorteContext);
  // O rascunho nasce ao abrir e não é reescrito pelas releituras: gravar no meio
  // da digitação (o short grava sozinho) não pode devolver o texto de antes.
  useEffect(() => {
    if (!aberto) {
      setRascunho(null);
      setUltimoEstilo(null);
    } else if (rascunho) setUltimoEstilo(rascunho.estilo);
    else if (efetivo) setRascunho(rascunhoDe(efetivo));
  }, [aberto, efetivo, rascunho]);
  const mudou = Boolean(rascunho && efetivo && JSON.stringify(edicaoDe(rascunho)) !== JSON.stringify(edicaoDe(rascunhoDe(efetivo))));
  return {
    efetivo,
    rascunho,
    origem: doCanal ? ('canal' as const) : vigente?.origem,
    estilo: rascunho?.estilo ?? (efetivo ? (efetivo.estilo === 'limpo' ? 'limpo' : 'atual') : (ultimoEstilo ?? 'atual')),
    /** O que a prévia desenha (null enquanto carrega). */
    componentes: efetivo && rascunho ? { ...componentesDoRascunho(efetivo, rascunho), marcas } : null,
    mudar: setRascunho,
    setEstilo: (estilo: 'atual' | 'limpo') => rascunho && setRascunho({ ...rascunho, estilo }),
    /** O palco que o preset salvo leva junto. */
    paraPreset: () => (rascunho ? edicaoDe(rascunho) : undefined),
    /** Aplica o palco de um preset no rascunho. */
    dePreset: (palco: unknown, modo?: ModoDoPreset) =>
      efetivo && setRascunho(rascunhoDe(comPalcoDoPreset(efetivo, palco, modo))),
    /** Grava o palco no corte, no projeto ou no canal (o modal da tela de Canais e o do padrão global). */
    aplicar: (aoTerminar?: () => void) => {
      if (!rascunho) return;
      if (doCanal) return efetivo && gravarNoCanal.gravar(efetivo.canal_id, edicaoDe(rascunho), aoTerminar);
      if (!projetoId) return;
      const corpo = { escopo: alvo, tipo, projeto_id: projetoId, corte_id: corteId ?? null };
      gravar.mutate({ ...corpo, componentes: edicaoDe(rascunho) }, { onSuccess: aoTerminar });
    },
    /** No corte ou no projeto, grava já o que mudou, e só termina depois de relido. */
    gravarPendente: async () => {
      if (!mudou || !rascunho || doCanal || !projetoId) return;
      const corpo = { escopo: alvo, tipo, projeto_id: projetoId, corte_id: corteId ?? null };
      await gravar.mutateAsync({ ...corpo, componentes: edicaoDe(rascunho) });
    },
    /**
     * Ainda não há palco lido: a leitura está a caminho, falhou, ou o que se leu deixou de valer. Um
     * preset guardado agora sairia sem o nome, o @ e o contorno, e um aplicado não os traria.
     */
    semLeitura: !rascunho,
    /** Não há palco para mostrar porque a leitura dele falhou. */
    ilegivel: !doCanal && !vigente && leitura.isError,
    reler: (): void => void leitura.refetch(),
    /** Larga o rascunho: ele nasce de novo do que vale, quando houver leitura. */
    refazer: () => setRascunho(null),
    /** Esquece o que o corte (ou o projeto) ajustou: volta a valer o nível de cima. */
    herdar: () => {
      if (alvo === 'global' || alvo === 'canal' || !projetoId) return;
      gravar.mutate(
        { escopo: alvo, tipo, projeto_id: projetoId, corte_id: corteId ?? null, componentes: null },
        { onSuccess: (resposta) => setRascunho(rascunhoDe(resposta.efetivo)) },
      );
    },
    salvando: gravar.isPending || gravarNoCanal.isPending,
    /** O rascunho difere do que está gravado (há o que salvar). */
    mudou,
  };
}

type EscopoDoPreset = 'corte' | 'projeto' | 'global';

/**
 * D-985: o palco do preset aplicado pelo atalho "Definir ▾ → preset" da escada
 * de escopos, sem abrir o modal. Grava no mesmo nível em que as telas vão: o
 * corte, o projeto ou (no global) o canal. Preset antigo, sem palco, não grava.
 * Devolve `false` quando o preset traz palco e o do nível ainda não foi lido:
 * quem chama não aplica o resto, senão o preset entraria pela metade.
 */
export function useAplicarPalcoDoPreset(projetoId: string, corteId: string) {
  const doCorte = usePalcoDoEscopo('horizontal', projetoId, corteId).data?.efetivo;
  const doProjeto = usePalcoDoEscopo('horizontal', projetoId).data?.efetivo;
  const doCanal = usePalcoDoCanalAtivo().data;
  const gravar = useGravarPalcoDoEscopo();
  const gravarNoCanal = useGravarNoCanal();
  return (escopo: EscopoDoPreset, palco: unknown, modo: ModoDoPreset): boolean => {
    if (!temPalco(palco)) return true;
    const efetivo = escopo === 'corte' ? doCorte : escopo === 'projeto' ? doProjeto : doCanal;
    if (!efetivo) return false;
    const componentes = edicaoDe(rascunhoDe(comPalcoDoPreset(efetivo, palco, modo)));
    if (escopo === 'global') {
      gravarNoCanal.gravar(efetivo.canal_id, componentes);
      return true;
    }
    gravar.mutate({
      escopo,
      tipo: 'horizontal',
      projeto_id: projetoId,
      corte_id: escopo === 'corte' ? corteId : null,
      componentes,
    });
    return true;
  };
}

/** Grava o palco do canal; o que cada corte e projeto herda muda junto. */
function useGravarNoCanal() {
  const qc = useQueryClient();
  const gravar = useGravarPalco();
  const gravarNoCanal = (canalId: string, edicao: PalcoComponentesEdicao, aoTerminar?: () => void) =>
    gravar.mutate(
      { canalId, edicao },
      {
        onSuccess: () => {
          void qc.invalidateQueries({ queryKey: ['palco-do-escopo'] });
          aoTerminar?.();
        },
      },
    );
  return { gravar: gravarNoCanal, isPending: gravar.isPending };
}
