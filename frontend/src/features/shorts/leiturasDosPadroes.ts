import { useMutationState, useQuery } from '@tanstack/react-query';
import type { PalcoDoEscopoEdicao } from '@/features/channels/api/canais';
import { api, dados } from '@/shared/api';
import { useLayoutPresets } from '@/shared/palco/useLayoutPresets';
import type { PalcoPadrao } from './shortsApi';
import { palcoLevadoKey, useEscolhaEmGravacao } from './trocarPadrao';
import { useArranjosDePalco, useGanchoPadrao, usePalcoDoCorte, usePalcoPadrao, useShortsDoCorte } from './useShortsDoCorte';

// O que o bloco dos padrões precisa ler, e em que pé cada leitura está. "Ainda não li" e "não
// consegui ler" não são "não há": dizer o valor de fábrica nessa hora era mentir sobre o corte.

export const GANCHO_DO_CANAL_KEY = ['shorts', 'gancho-padrao-do-canal'] as const;
export const URL_DO_GANCHO_DO_CANAL = '/api/presets/gancho/padrao-do-canal';

export function useGanchoDoCanal() {
  return useQuery({
    queryKey: GANCHO_DO_CANAL_KEY,
    queryFn: async () => (await dados(api.GET(URL_DO_GANCHO_DO_CANAL))).preset_id,
  });
}

/** O palco padrão com a escolha que ainda está sendo gravada por cima. */
export function usePalcoNaTela(corteId: string) {
  const { data } = usePalcoPadrao(corteId);
  const gravando = useEscolhaEmGravacao(corteId, 'palco', 'padrao');
  return { palco: data && { ...data, palco_padrao: gravando ?? data.palco_padrao }, gravando: gravando !== undefined };
}

/** O palco que vale no corte e o nível de onde ele vem (RN-81); tudo vazio = o automático. */
export interface PalcoQueVale {
  id: string;
  nome: string;
  origem: 'corte' | 'live' | 'canal' | '';
}

const NENHUM_PALCO: PalcoQueVale = { id: '', nome: '', origem: '' };

/** De quem é o palco, do jeito que se lê: "padrão da live", "palco do canal". */
export const DO_NIVEL = { corte: 'do corte', live: 'da live', canal: 'do canal' } as const;

/**
 * A escolha do corte, ou o que ele herda. Quem resolve a herança é o servidor (`herda`); aqui só
 * se olha se o corte escolheu, porque a escolha aparece na tela antes de a releitura chegar.
 */
export function palcoQueVale(palco: Pick<PalcoPadrao, 'palco_padrao' | 'herda' | 'disponiveis'> | undefined): PalcoQueVale {
  if (!palco?.palco_padrao) return palco?.herda ?? NENHUM_PALCO;
  const nome = palco.disponiveis?.find((preset) => preset.id === palco.palco_padrao)?.nome ?? '';
  return { id: palco.palco_padrao, nome, origem: 'corte' };
}

/** "da live" ou "do canal" quando o corte herda; `undefined` quando escolheu ou não há palco. */
export const deQuemHerda = ({ origem }: PalcoQueVale) =>
  origem === 'live' || origem === 'canal' ? DO_NIVEL[origem] : undefined;

/** O padrão que o trecho segue, com o dono: "padrão da live · Rosto cheio". */
export function nomeDoPadraoQueVale(palco: PalcoPadrao | undefined) {
  const { origem, nome } = palcoQueVale(palco);
  return origem ? `padrão ${DO_NIVEL[origem]} · ${nome}` : 'automático';
}

interface Leitura {
  data: unknown;
  isError: boolean;
}

/** O que dizer no lugar de um valor que depende destas leituras; `null` = todas chegaram. */
export function oQueFalta(...leituras: Leitura[]): string | null {
  const faltam = leituras.filter((leitura) => leitura.data === undefined);
  if (faltam.length === 0) return null;
  return faltam.some((leitura) => leitura.isError) ? 'não consegui ler' : 'carregando…';
}

/**
 * O preset escolhido dentro da lista. Lida a lista e sem ele nela, é "não consegui ler", e não "carregando".
 * `sumiu`: nem a lista nem o servidor, em `disponiveis`, o conhecem. Só a lista não basta: um palco
 * criado em outra aba ainda não está nela.
 */
export function oEscolhidoNaLista<T extends { id: string }>(
  lista: { data: T[] | undefined; isError: boolean; isFetching: boolean },
  id: string,
  disponiveis: { id: string }[],
) {
  const data = lista.data?.find((preset) => preset.id === id);
  const lida = lista.data !== undefined && !lista.isError && !lista.isFetching;
  return { data, isError: lista.isError || !lista.isFetching, sumiu: Boolean(id) && lida && !data && !disponiveis.some((preset) => preset.id === id) };
}

function useTodasAsLeituras(corteId: string) {
  return [
    usePalcoPadrao(corteId), useGanchoPadrao(corteId), useGanchoDoCanal(), useShortsDoCorte(corteId),
    useLayoutPresets({ tipo: 'palco_short' }), useArranjosDePalco(corteId), usePalcoDoCorte(corteId),
  ];
}

/**
 * Falta a primeira resposta de alguma leitura. O bloco fica acima dos cartões e cresce a cada
 * uma: mostrá-los antes faz o botão descer debaixo do ponteiro. Quem falhou já respondeu, para
 * uma leitura quebrada não esconder os cartões, nem enquanto ela é tentada de novo.
 */
export function usePadroesPorLer(corteId: string) {
  return useTodasAsLeituras(corteId).some((leitura) => !leitura.isFetched && leitura.failureCount === 0);
}

export function useLeiturasDosPadroes(corteId: string) {
  const leituras = useTodasAsLeituras(corteId);
  return {
    falharam: leituras.filter((leitura) => leitura.isError),
    carregando: leituras.some((leitura) => leitura.isLoading),
  };
}

/**
 * O palco do preset que não chegou ao corte. As linhas mostram o preset escolhido, e nada nelas
 * diria que o cabeçalho e o contorno dele ficaram para trás.
 *
 * Só vale enquanto aquele preset for o do corte: com outro escolhido, ou nenhum, levar de novo
 * gravaria no corte o palco de um preset que ele não segue.
 */
export function usePalcoNaoLevado(corteId: string) {
  const { palco } = usePalcoNaTela(corteId);
  const levado = useMutationState({
    filters: { mutationKey: palcoLevadoKey(corteId) },
    select: ({ state }) => ({ erro: state.error, palco: state.variables as PalcoLevado }),
  }).at(-1);
  return levado?.erro && levado.palco.presetId === palco?.palco_padrao ? levado : null;
}

export interface PalcoLevado {
  presetId: string;
  corpo: PalcoDoEscopoEdicao;
}

/** O escolhido fica entre as opções mesmo quando a lista não o traz: sem ele, o select diria "cada trecho decide". */
export function comOEscolhido(opcoes: { id: string; nome: string }[], escolhido: string, nome = 'nome não lido') {
  return !escolhido || opcoes.some((opcao) => opcao.id === escolhido) ? opcoes : [...opcoes, { id: escolhido, nome }];
}
