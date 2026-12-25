import { useEffect, useEffectEvent, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useBlocker } from 'react-router-dom';
import { TEMAS_KEY } from '@/features/editor/temas/usePassagensDoCorte';
import { criarFilaDeGravacao, type EstadoDaGravacao } from './filaDeGravacao';
import { montagensApi, type EscolhaDaMontagem, type ItemDaMontagem } from './montagensApi';
import { escolhasDosItens } from './regrasDaMontagem';

const COMECADAS_KEY = [...TEMAS_KEY, 'montagens'] as const;
const montagemKey = (temaId: string) => ['montagem-do-tema', temaId] as const;

export function useMontagensComecadas() {
  return useQuery({
    queryKey: COMECADAS_KEY,
    queryFn: montagensApi.listar,
    select: (resposta) => resposta.montagens ?? [],
  });
}

export function useMontagem(temaId: string) {
  return useQuery({
    queryKey: montagemKey(temaId),
    queryFn: () => montagensApi.ler(temaId),
    // Quem edita parte do que está gravado agora, nunca de uma cópia de outra visita.
    gcTime: 0,
  });
}

/** O roteiro na tela: cada mudança se grava sozinha, e sair espera o que falta gravar. */
export function useRoteiro(temaId: string, gravados: ItemDaMontagem[]) {
  const qc = useQueryClient();
  const [itens, setItens] = useState(gravados);
  const [gravacao, setGravacao] = useState<EstadoDaGravacao>({ situacao: 'salvo' });
  const [fila] = useState(() =>
    criarFilaDeGravacao<EscolhaDaMontagem[]>({
      enviar: async (escolhas) => {
        qc.setQueryData(montagemKey(temaId), await montagensApi.gravar(temaId, escolhas));
        void qc.invalidateQueries({ queryKey: COMECADAS_KEY });
      },
      aoMudar: setGravacao,
    }),
  );
  const saida = useSaidaQueGrava(gravacao.situacao !== 'salvo', fila.gravarJa);

  return {
    itens,
    gravacao,
    saida,
    mudar: (novos: ItemDaMontagem[]) => {
      setItens(novos);
      fila.agendar(escolhasDosItens(novos));
    },
    tentarDeNovo: () => {
      setGravacao({ situacao: 'salvando' });
      void fila.gravarJa().catch(() => undefined);
    },
  };
}

/** Trocar de tela espera a gravação; se ela falha, o operador decide se perde a mudança. */
function useSaidaQueGrava(sujo: boolean, gravarJa: () => Promise<void>) {
  const [falhou, setFalhou] = useState(false);
  const bloqueio = useBlocker(
    ({ currentLocation, nextLocation }) => sujo && currentLocation.pathname !== nextLocation.pathname,
  );
  const gravarEntaoSair = useEffectEvent(() => {
    if (bloqueio.state !== 'blocked') return;
    gravarJa().then(
      () => bloqueio.proceed(),
      () => setFalhou(true),
    );
  });
  useEffect(() => {
    gravarEntaoSair();
  }, [bloqueio.state]);

  useEffect(() => {
    if (!sujo) return;
    const avisar = (evento: BeforeUnloadEvent) => evento.preventDefault();
    window.addEventListener('beforeunload', avisar);
    return () => window.removeEventListener('beforeunload', avisar);
  }, [sujo]);

  return {
    perguntar: falhou && bloqueio.state === 'blocked',
    ficar: () => {
      setFalhou(false);
      bloqueio.reset?.();
    },
    descartar: () => bloqueio.proceed?.(),
  };
}
