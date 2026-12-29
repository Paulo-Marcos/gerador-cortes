import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { useCorte } from '@/features/editor/useCortes';
import type { PalcoDoEscopoEdicao } from '@/features/channels/api/canais';
import { PALCO_DO_ESCOPO_KEY, useGravarPalcoDoEscopo } from '@/features/channels/palcoDoEscopo';
import type { EstiloDoPalco } from '@/shared/palco/presetsPorEstilo';
import type { PalcoShortPreset } from '@/types/presets';
import { useApagarPalco } from './apagarPalco';
import { usePalcoDoShort } from './PalcoDoShortNoModal';
import type { PalcoLevado } from './leiturasDosPadroes';
import { palcoLevadoKey } from './trocarPadrao';
import { useGuardarPresetPadrao, type GuardaDePreset } from './useShortsDoCorte';

// D-960: o preset do short leva o palco do estilo, e não só o arranjo.
//
// "Eu salvo, só que não fica atrelado ao preset." Dois furos davam isso. O
// editor de preset aberto pelos padrões do corte guardava só a foto do trecho
// (arranjo, janelas, textura, legenda) — sem o estilo, o preset nascia "do
// antigo" e sumia da lista do limpo; sem o palco, nome, @ e cabeçalho ficavam
// fora. E escolher o preset como padrão do corte só apontava o id: o palco que
// ele leva nunca chegava ao corte, então os shorts seguiam com o do canal.

/** A foto do trecho com o estilo e o palco em que o preset foi montado. */
export function presetComPalco<P>(foto: PalcoShortPreset, estilo: EstiloDoPalco, palco: P) {
  return { ...foto, estilo, palco };
}

/** O PUT que leva o palco do preset ao corte; `null` quando não há o que levar. */
export function corpoDoPalcoNoCorte(
  payload: unknown,
  { corteId, projetoId }: { corteId: string; projetoId: string | undefined },
): PalcoDoEscopoEdicao | null {
  const palco = (payload as { palco?: unknown } | null | undefined)?.palco;
  if (!projetoId || !palco || typeof palco !== 'object') return null;
  return {
    escopo: 'corte',
    tipo: 'short',
    projeto_id: projetoId,
    corte_id: corteId,
    componentes: palco as PalcoDoEscopoEdicao['componentes'],
  };
}

/** A gravação do palco no corte, com o preset de onde ele veio. */
export function useLevarPalco(corteId: string) {
  const gravar = useGravarPalcoDoEscopo();
  return useMutation({
    mutationKey: palcoLevadoKey(corteId),
    // A falha não se vê em mais lugar nenhum: precisa durar mesmo com a tela fechada.
    gcTime: Infinity,
    mutationFn: ({ corpo }: PalcoLevado) => gravar.mutateAsync(corpo),
  });
}

/** Grava no corte o palco do preset que virou o padrão dele. */
export function useLevarPalcoDoPresetAoCorte(corteId: string) {
  const projetoId = useCorte(corteId).data?.projeto_id;
  const qc = useQueryClient();
  const levar = useLevarPalco(corteId);
  return (payload: unknown) => {
    const corpo = corpoDoPalcoNoCorte(payload, { corteId, projetoId });
    // Quem chama já gravou a escolha: o preset é o que o corte segue agora.
    const presetId = qc.getQueryData<{ palco_padrao: string }>(['shorts', 'palco-padrao', corteId])?.palco_padrao ?? '';
    if (corpo) levar.mutate({ presetId, corpo });
  };
}

/**
 * O palco do preset em edição: nasce do que vale no corte com o palco do
 * preset por cima, e só sai dali quando o preset é salvo — nada grava no corte
 * enquanto se edita.
 */
export function usePalcoDoPresetEmEdicao(corteId: string, payloadDoPreset: unknown) {
  const palco = usePalcoDoShort(corteId, true);
  const semeado = useRef(false);
  const { efetivo, dePreset } = palco;
  useEffect(() => {
    if (!efetivo || semeado.current) return;
    semeado.current = true;
    dePreset((payloadDoPreset as { palco?: unknown } | null | undefined)?.palco);
  }, [efetivo, dePreset, payloadDoPreset]);
  // D-1208: o `mudou` do palco compara com o do corte, que o preset já difere ao abrir.
  // O que pede confirmação é o que o operador mexeu.
  const [editado, setEditado] = useState(false);
  return {
    ...palco,
    editado,
    mudar: (rascunho: Parameters<typeof palco.mudar>[0]) => {
      setEditado(true);
      palco.mudar(rascunho);
    },
    setEstilo: (estilo: 'atual' | 'limpo') => {
      setEditado(true);
      palco.setEstilo(estilo);
    },
  };
}

/**
 * A guarda do preset de palco dos padrões: virar o padrão do corte leva o palco
 * do preset ao corte — só depois de salvo, porque o `onClose` da guarda também
 * roda ao apagar.
 */
export function useGuardarPresetDePalco({
  corteId,
  editando,
  jaEhPadrao,
  onClose,
}: {
  corteId: string;
  editando: { id: string; nome: string } | null;
  /** O corte já segue este preset: salvo, ele leva o palco ao corte mesmo sem "usar como padrão". */
  jaEhPadrao: boolean;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const levar = useLevarPalcoDoPresetAoCorte(corteId);
  const levarAoSalvar = useRef<unknown>(null);
  const guarda = useGuardarPresetPadrao({
    tipo: 'palco_short',
    corteId,
    editando,
    onClose: () => {
      // RN-81: o corte que herda este preset lê dele o nome, o @ e o contorno.
      void qc.invalidateQueries({ queryKey: PALCO_DO_ESCOPO_KEY });
      if (levarAoSalvar.current) levar(levarAoSalvar.current);
      onClose();
    },
  });
  // RN-81: o do preset em geral não sabe quem o segue, e aqui apagar pode mudar outros cortes.
  const { apagar, apagando, erro } = useApagarPalco();
  const salvar = (nome: string, payload: GuardaDePreset['payload'], virarPadrao: boolean) => {
    levarAoSalvar.current = virarPadrao || jaEhPadrao ? payload : null;
    return guarda.salvar(nome, payload, virarPadrao);
  };
  return {
    ...guarda,
    salvar,
    apagando,
    erro: guarda.erro ?? erro,
    apagar: () => void (editando && apagar(editando, onClose)),
  };
}

interface Opcao {
  id: string;
  nome: string;
}

/**
 * Os palcos que o select dos padrões oferece: só os do estilo ativo. O padrão
 * já escolhido de outro estilo fica, marcado — sumir com ele faria o select
 * dizer "cada trecho decide" sobre um corte que tem padrão.
 */
export function opcoesDoPalcoPadrao(
  disponiveis: readonly Opcao[],
  doEstilo: readonly { id: string }[],
  escolhido: string,
): Opcao[] {
  const ids = new Set(doEstilo.map((preset) => preset.id));
  return disponiveis
    .filter((preset) => ids.has(preset.id) || preset.id === escolhido)
    .map((preset) => (ids.has(preset.id) ? preset : { ...preset, nome: `${preset.nome} (outro estilo)` }));
}
