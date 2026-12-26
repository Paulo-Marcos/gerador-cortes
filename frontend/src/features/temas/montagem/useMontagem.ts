import { useEffect, useEffectEvent, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useBlocker } from 'react-router-dom';
import { useToast } from '@/components/ui/toaster';
import { TEMAS_KEY } from '@/features/editor/temas/usePassagensDoCorte';
import { mensagemErro } from '@/lib/mensagemErro';
import { criarFilaDeGravacao, type EstadoDaGravacao } from './filaDeGravacao';
import { montagensApi, type EscolhaDaMontagem, type ItemDaMontagem } from './montagensApi';
import { escolhasDosItens } from './regrasDaMontagem';

const COMECADAS_KEY = [...TEMAS_KEY, 'montagens'] as const;
const OLHAR_A_MONTAGEM_MS = 3_000;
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
    refetchInterval: (query) => (query.state.data?.video?.situacao === 'montando' ? OLHAR_A_MONTAGEM_MS : false),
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
        const gravada = await montagensApi.gravar(temaId, escolhas);
        // A leitura que saiu antes de gravar traria o roteiro velho por cima deste.
        await qc.cancelQueries({ queryKey: montagemKey(temaId) });
        qc.setQueryData(montagemKey(temaId), gravada);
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
    gravarJa: fila.gravarJa,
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

/** RN-69. Grava antes o que falta: o vídeo sai do roteiro que está na tela. */
export function useGerarVideo(temaId: string, gravarJa: () => Promise<void>) {
  const qc = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: async () => {
      await gravarJa();
      return montagensApi.gerarVideo(temaId);
    },
    onError: (erro) => notify(mensagemErro(erro, 'Não foi possível gerar o vídeo.'), { tone: 'error' }),
    // Também na falha: outra aba pode ter mudado o que esta mostra. Espera a releitura, para
    // o botão não voltar antes de a tela saber que a montagem começou.
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ['projetos'] });
      return qc.invalidateQueries({ queryKey: montagemKey(temaId) });
    },
  });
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
