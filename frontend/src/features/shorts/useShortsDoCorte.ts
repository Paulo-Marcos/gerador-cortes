import { useEffect, useRef } from 'react';
import { useIsMutating, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  useDeleteLayoutPreset,
  useSaveLayoutPreset,
  useUpdateLayoutPreset,
} from '@/shared/palco/useLayoutPresets';
import type {
  AtualizarLayoutPresetRequest,
  CriarLayoutPresetRequest,
  GanchoShortPreset,
  LayoutPresetTipo,
  PalcoShortPreset,
} from '@/types/presets';
import { type AtualizarPostBody, type CapaDoShortApi, type GerarCapaBody, shortsApi, type AtualizarShortBody } from './shortsApi';
import { mostrarNaLista } from './trechoNaLista';
import { brutoNaTela, FIRES_KEY } from './useFires';
import { relerAvisoDaCapa } from './releituraDaCapa';
import { guardarPost, lerPost, postDoShortKey } from './releituraDoPost';
import { relerOPlano } from './relerOPlano';
import { gravacaoKey, guardarEscolha, relerJuntas } from './trocarPadrao';
import { transcricaoDoCorteKey } from './legendasDoCorte';
import type { ProviderIA } from '@/lib/providerIa';

export const shortsDoCorteKey = (corteId: string) => ['shorts', 'corte', corteId] as const;

export { postDoShortKey };
/** A escrita do post pela IA — quem não a disparou precisa saber que ela corre. */
export const gerarPostKey = (shortId: string) => ['shorts', 'post', 'gerar', shortId] as const;

/** D-565 (onda 4): o quadro de capa de UM short. */
export const capaDoShortKey = (shortId: string) => ['shorts', 'capa', shortId] as const;
export const promptDaCapaKey = (shortId: string) => ['shorts', 'capa', 'prompt', shortId] as const;

/** Prefixo de tudo que descreve palco — invalidar aqui atinge o corte E os shorts. */
export const PALCO_KEY = ['shorts', 'palco'] as const;
const ATUALIZAR_KEY = ['shorts', 'atualizar'] as const;

export function useShortsDoCorte(corteId: string) {
  return useQuery({
    queryKey: shortsDoCorteKey(corteId),
    queryFn: () => shortsApi.listarDoCorte(corteId),
    enabled: Boolean(corteId),
  });
}

interface AtualizarArgs extends AtualizarShortBody {
  shortId: string;
}

/** `aoFalhar` ouve toda gravação que falha; o `onError` do `mutate`, só a última. */
export function useAtualizarShort(corteId: string, aoFalhar?: (erro: Error) => void) {
  const qc = useQueryClient();
  const lista = shortsDoCorteKey(corteId);
  const chave = [...ATUALIZAR_KEY, corteId];
  return useMutation({
    mutationKey: chave,
    // Uma de cada vez, na ordem dos gestos: em paralelo, a mais velha podia chegar por último.
    scope: { id: chave.join('/') },
    mutationFn: ({ shortId, ...body }: AtualizarArgs) => shortsApi.atualizar(shortId, body),
    onMutate: ({ shortId, ...body }) => mostrarNaLista(qc, lista, shortId, body),
    onError: (erro, _, desfazerNaTela) => {
      desfazerNaTela?.();
      aoFalhar?.(erro);
    },
    // Relê o que deriva do trecho, e só a última da fila. O plano pedido antes não serve mais.
    onSettled: () => {
      if (qc.isMutating({ mutationKey: chave }) > 1) return;
      const padroes = [['shorts', 'palco-padrao', corteId], ganchoPadraoKey(corteId), ['shorts', 'sincronia'], ['shorts', 'capa', 'prompt']];
      for (const queryKey of [lista, FIRES_KEY, ...padroes]) void qc.invalidateQueries({ queryKey });
      relerOPlano(qc, [...PALCO_KEY, 'desenho']);
    },
  });
}

// D-460: descartar o bruto encerra a fabrica de shorts daquele corte, entao o
// Fire some da lista — invalidar FIRES_KEY e o que faz a tela contar a verdade.
export function useDescartarBruto() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (corteId: string) => shortsApi.descartarBruto(corteId),
    onSuccess: () => qc.invalidateQueries({ queryKey: FIRES_KEY }),
  });
}

// D-593: finalizar tira o corte da fila e reabrir o devolve. O estado mora na
// lista de Fires — de onde a fila E o cabeçalho do corte leem —, então é ela
// que precisa ser invalidada.
export function useMarcarFinalizado() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ corteId, finalizado }: { corteId: string; finalizado: boolean }) =>
      shortsApi.marcarFinalizado(corteId, finalizado),
    onSuccess: () => qc.invalidateQueries({ queryKey: FIRES_KEY }),
  });
}

// D-466: o render e sincrono e demora (ffmpeg + Remotion + composicao). A tela
// segura o botao pelo isPending em vez de fingir que terminou.
/** D-568: a chave do progresso de um short — o disparo precisa alcançá-la. */
export const progressoKey = (shortId: string) => ['shorts', 'progresso', shortId] as const;

export function useRenderizarShort(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (shortId: string) => shortsApi.renderizar(shortId),
    onSuccess: (_dados, shortId) => {
      // RN-91: o render pôs a IA a escrever o post; reler liga o acompanhamento.
      void qc.invalidateQueries({ queryKey: postDoShortKey(shortId) });
      void qc.invalidateQueries({ queryKey: shortsDoCorteKey(corteId) });
      void qc.invalidateQueries({ queryKey: FIRES_KEY });
      void qc.invalidateQueries({ queryKey: progressoKey(shortId) });
    },
  });
}

// D-485: o disparo volta na hora; quem acompanha e o `useProgressoRender`.
export function useRenderizarPrevia(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (shortId: string) => shortsApi.renderizarPrevia(shortId),
    onSuccess: (_dados, shortId) => {
      void qc.invalidateQueries({ queryKey: shortsDoCorteKey(corteId) });
      void qc.invalidateQueries({ queryKey: progressoKey(shortId) });
    },
  });
}

/**
 * D-485: acompanha o render de UM short enquanto ele corre.
 *
 * O polling so existe enquanto ha algo rodando — sem isso a tela bateria no
 * backend de dois em dois segundos para sempre, por candidato, mesmo com todos
 * parados. `refetchInterval` devolvendo `false` desliga sozinho.
 *
 * Quando termina, invalida a lista: e la que o caminho do arquivo aparece.
 *
 * ## D-568: por que clicar em "Gerar previa" nao mostrava nada
 *
 * Este desligar-sozinho era o problema. Ao montar, o card consulta uma vez, nao
 * ha render em curso, `concluido` vem indefinido — e o `refetchInterval` decide
 * `false` PARA SEMPRE. O disparo comecava no backend (que registra o progresso
 * de forma sincrona, em `render_short.disparar`), e a tela nunca mais
 * perguntava. Dai os tres sintomas de um defeito so: o clique parecia nao fazer
 * nada, o painel de passos nunca aparecia, e o arquivo pronto so surgia com F5.
 *
 * A correcao nao e polling eterno — e o DISPARO avisar. As duas mutations
 * invalidam esta chave, o que forca uma releitura; ela volta com
 * `concluido: false` e o intervalo religa sozinho.
 */
export function useProgressoRender(shortId: string, corteId: string, ativo: boolean) {
  const qc = useQueryClient();
  const jaInvalidou = useRef(false);

  const query = useQuery({
    queryKey: progressoKey(shortId),
    queryFn: () => shortsApi.progresso(shortId),
    enabled: ativo,
    refetchInterval: (q) => (q.state.data?.render?.concluido === false ? 2000 : false),
    // D-568: continuar perguntando mesmo com a aba em segundo plano.
    //
    // Por padrao o react-query PAUSA o intervalo quando `document.hidden` e
    // verdadeiro — e o proprio painel convida o operador a sair ("Pode sair
    // desta tela: o render continua"). Com a pausa, ele saia, voltava e via o
    // cronometro parado no instante em que virou as costas; o arquivo pronto so
    // aparecia com F5.
    //
    // O custo e limitado por construcao: este intervalo so existe enquanto
    // `concluido === false`, ou seja, enquanto ha de fato um render em curso.
    refetchIntervalInBackground: true,
  });

  const concluido = query.data?.render?.concluido;
  useEffect(() => {
    if (concluido && !jaInvalidou.current) {
      jaInvalidou.current = true;
      void qc.invalidateQueries({ queryKey: shortsDoCorteKey(corteId) });
    }
    if (concluido === false) jaInvalidou.current = false;
  }, [concluido, corteId, qc]);

  return query.data?.render ?? null;
}

/**
 * D-568: o log do worker, enquanto o render corre.
 *
 * Acompanha o mesmo ritmo do progresso e pela mesma razão: o arquivo cresce
 * durante a execução, e olhar uma vez mostraria só o começo. Depois que termina
 * ele para de mudar, então o polling se desliga junto — a última leitura já traz
 * a linha de `Fim` com a duração, que é o que se quer ver no fim.
 */
export function useLogDoRender(shortId: string, ativo: boolean) {
  return useQuery({
    queryKey: ['shorts', 'log', shortId],
    queryFn: () => shortsApi.logDoRender(shortId),
    enabled: ativo,
    refetchInterval: ativo ? 3000 : false,
    refetchIntervalInBackground: true,
  });
}

/** D-570: o palco padrão do corte — o que todos os shorts herdam. */
export function usePalcoPadrao(corteId: string) {
  return useQuery({
    queryKey: ['shorts', 'palco-padrao', corteId],
    queryFn: () => shortsApi.palcoPadrao(corteId),
    enabled: Boolean(corteId),
  });
}

// A herança é resolvida na LEITURA: trocar o padrão muda o plano de quem não customizou. Quem
// grava espera reler o padrão e a lista: antes disso a tela ainda mostra o velho.
function invalidarPalco(qc: ReturnType<typeof useQueryClient>, corteId: string) {
  void qc.invalidateQueries({ queryKey: PALCO_KEY });
  return relerJuntas(qc, ['shorts', 'palco-padrao', corteId], shortsDoCorteKey(corteId));
}

export function useDefinirPalcoPadrao(corteId: string, aoDefinir?: (presetId: string) => void) {
  const qc = useQueryClient();
  return useMutation({
    mutationKey: gravacaoKey(corteId, 'palco', 'padrao'),
    mutationFn: (presetId: string) => shortsApi.definirPalcoPadrao(corteId, presetId),
    ...guardarEscolha(qc, ['shorts', 'palco-padrao', corteId], 'palco_padrao', () => invalidarPalco(qc, corteId), aoDefinir),
  });
}

export function useSeguirPalcoPadrao(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationKey: gravacaoKey(corteId, 'palco', 'seguir'),
    mutationFn: () => shortsApi.seguirPalcoPadrao(corteId),
    onSuccess: () => invalidarPalco(qc, corteId),
  });
}

/** D-594: o gancho padrão do corte — a aparência que todos os trechos herdam. */
export const ganchoPadraoKey = (corteId: string) => ['shorts', 'gancho-padrao', corteId] as const;

export function useGanchoPadrao(corteId: string) {
  return useQuery({
    queryKey: ganchoPadraoKey(corteId),
    queryFn: () => shortsApi.ganchoPadrao(corteId),
    enabled: Boolean(corteId),
  });
}

/** O que mostra o gancho RESOLVIDO: o padrão, a lista (com os customizados) e os planos. */
function invalidarGancho(qc: ReturnType<typeof useQueryClient>, corteId: string) {
  void qc.invalidateQueries({ queryKey: PALCO_KEY });
  return relerJuntas(qc, ganchoPadraoKey(corteId), shortsDoCorteKey(corteId));
}

export function useDefinirGanchoPadrao(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationKey: gravacaoKey(corteId, 'gancho', 'padrao'),
    mutationFn: (presetId: string) => shortsApi.definirGanchoPadrao(corteId, presetId),
    ...guardarEscolha(qc, ganchoPadraoKey(corteId), 'gancho_padrao', () => invalidarGancho(qc, corteId)),
  });
}

export function useSeguirGanchoPadrao(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationKey: gravacaoKey(corteId, 'gancho', 'seguir'),
    mutationFn: () => shortsApi.seguirGanchoPadrao(corteId),
    onSuccess: () => invalidarGancho(qc, corteId),
  });
}

/** Regravar um preset muda o que os trechos herdam — sem trocar o id escolhido. */
export function useInvalidarPadroes(corteId: string) {
  const qc = useQueryClient();
  return () => {
    void invalidarGancho(qc, corteId);
    void qc.invalidateQueries({ queryKey: ['shorts', 'palco-padrao', corteId] });
  };
}

/** D-595: os dois presets que o menu de padrões do corte cria e edita. */
export type TipoDePresetPadrao = Extract<LayoutPresetTipo, 'palco_short' | 'gancho_short'>;

interface PresetEmEdicao {
  id: string;
  nome: string;
}

/** As gravações de que guardar um preset padrão depende. */
export interface PassosDaGuarda {
  criar: (body: CriarLayoutPresetRequest) => Promise<{ id: string }>;
  regravar: (args: { id: string; body: AtualizarLayoutPresetRequest }) => Promise<{ id: string }>;
  definirPadrao: (presetId: string) => Promise<unknown>;
  invalidarPadroes: () => void;
}

export interface GuardaDePreset {
  tipo: TipoDePresetPadrao;
  /** `null` = preset novo. */
  editando: PresetEmEdicao | null;
  nome: string;
  payload: PalcoShortPreset | GanchoShortPreset;
  virarPadrao: boolean;
}

/**
 * D-594/D-595: cria ou regrava o preset e decide o que o corte passa a herdar.
 *
 * Fica fora do hook para ser testada sem React: a ordem das gravações é a
 * parte que pode quebrar, e ela não depende de tela.
 */
export async function guardarPresetPadrao(passos: PassosDaGuarda, guarda: GuardaDePreset) {
  const nome = guarda.nome.trim();
  const salvo = guarda.editando
    ? await passos.regravar({ id: guarda.editando.id, body: { nome, payload: guarda.payload } })
    : await passos.criar({ nome, tipo: guarda.tipo, payload: guarda.payload });
  // Regravar o preset que já é o padrão muda o que os trechos herdam sem
  // trocar o id — sem invalidar, a página seguiria desenhando a versão velha.
  if (guarda.virarPadrao) await passos.definirPadrao(salvo.id);
  else passos.invalidarPadroes();
}

const ROTULO_DO_PRESET: Record<TipoDePresetPadrao, string> = {
  palco_short: 'palco',
  gancho_short: 'gancho',
};

/** D-595: o ciclo salvar/apagar dos editores de preset do menu de padrões. */
export function useGuardarPresetPadrao({
  tipo,
  corteId,
  editando,
  onClose,
}: {
  tipo: TipoDePresetPadrao;
  corteId: string;
  editando: PresetEmEdicao | null;
  onClose: () => void;
}) {
  const criar = useSaveLayoutPreset();
  const regravar = useUpdateLayoutPreset();
  const invalidarPadroes = useInvalidarPadroes(corteId);
  const apagarPreset = useDeleteLayoutPreset(invalidarPadroes);
  // Os dois montados sempre: escolher um só exigiria chamar hook condicionalmente.
  const definirPalco = useDefinirPalcoPadrao(corteId);
  const definirGancho = useDefinirGanchoPadrao(corteId);
  const definirPadrao = tipo === 'palco_short' ? definirPalco : definirGancho;

  const gravando = criar.isPending || regravar.isPending || definirPadrao.isPending;
  const erro = (criar.error ?? regravar.error ?? definirPadrao.error ?? apagarPreset.error)
    ?.message;

  const salvar = async (
    nome: string,
    payload: GuardaDePreset['payload'],
    virarPadrao: boolean,
  ) => {
    const passos: PassosDaGuarda = {
      criar: criar.mutateAsync,
      regravar: regravar.mutateAsync,
      definirPadrao: definirPadrao.mutateAsync,
      invalidarPadroes,
    };
    try {
      await guardarPresetPadrao(passos, { tipo, editando, nome, payload, virarPadrao });
      onClose();
    } catch {
      // O erro já está no estado da mutation e aparece no rodapé.
    }
  };

  const apagar = () => {
    if (!editando || !confirm(`Apagar o preset de ${ROTULO_DO_PRESET[tipo]} "${editando.nome}"?`)) {
      return;
    }
    apagarPreset.mutate(editando.id, {
      // A releitura mora no hook: fechar o editor antes da resposta a perderia aqui.
      onSuccess: () => {
        onClose();
      },
    });
  };

  return { gravando, erro, apagando: apagarPreset.isPending, salvar, apagar };
}

export function usePreviaPublicacao(shortId: string | null) {
  return useQuery({
    queryKey: ['shorts', 'publicacao', shortId],
    queryFn: () => shortsApi.previaPublicacao(shortId as string),
    enabled: Boolean(shortId),
  });
}

// D-468/469/470: um mutate so para os dois modos. Quem decide se e upload por
// API ou pasta pronta e o destino, no backend — a tela nao precisa saber.
export function usePublicarShort(conferir: () => Promise<void> = async () => {}) {
  return useMutation({
    mutationFn: ({ shortId, plataforma, semCapa }: { shortId: string; plataforma: string; semCapa?: boolean }) =>
      conferir().then(() => shortsApi.publicar(shortId, plataforma, semCapa)),
  });
}

// D-479: as palavras mudam com o bruto e a transcricao (quem os refaz descarta
// este cache, D-972) — nunca por aprovacao ou arraste. Fora do `shortsDoCorteKey` de
// proposito: senao cada PATCH baixaria de novo milhares de palavras.
export function useTranscricaoDoCorte(corteId: string) {
  return useQuery({
    queryKey: transcricaoDoCorteKey(corteId),
    queryFn: () => shortsApi.transcricaoDoCorte(corteId),
    enabled: Boolean(corteId),
    staleTime: Infinity,
  });
}

/**
 * D-541: a onda do bruto. Relida ao abrir a tela, e só aí: o bruto pode ter sido
 * refeito desde a última visita, e o <video> que ela acompanha também é lido ali.
 *
 * `retry: false` porque as duas falhas possíveis são definitivas até o operador
 * agir: não há bruto (404) ou o arquivo está quebrado (422). Insistir três
 * vezes só atrasaria a régua lisa que a tela já sabe mostrar.
 */
export function useOndaDoBruto(corteId: string) {
  return useQuery({
    queryKey: ['shorts', 'onda-bruto', corteId],
    queryFn: () => shortsApi.picosDoBruto(corteId),
    enabled: Boolean(corteId),
    staleTime: Infinity,
    refetchOnMount: 'always',
    retry: false,
  });
}

// D-507: o catalogo passou a depender do CORTE, e nao so do sistema: o que ele
// devolve inclui o que as regioes daquele corte permitem montar. Cache eterno
// por corte — as regioes so mudam quando o operador troca o preset, e isso ja
// invalida a chave do palco.
export function useArranjosDePalco(corteId: string) {
  return useQuery({
    queryKey: [...PALCO_KEY, 'arranjos', corteId],
    queryFn: () => shortsApi.arranjosDePalco(corteId),
    enabled: Boolean(corteId),
    staleTime: Infinity,
  });
}

export function usePalcoDoCorte(corteId: string) {
  return useQuery({
    queryKey: [...PALCO_KEY, 'corte', corteId],
    queryFn: () => shortsApi.palcoDoCorte(corteId),
    enabled: Boolean(corteId),
  });
}

// Trocar o preset muda as regioes, e as regioes mudam o modelo sugerido de TODO
// candidato do corte — dai invalidar a lista tambem.
export function useEscolherPreset(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (presetId: string) => shortsApi.escolherPreset(corteId, presetId),
    // D-490: trocar o preset muda TAMBEM o plano desenhavel de cada short, e
    // essa query nao era invalidada. A chave dela carrega o modelo, nao o
    // preset, entao permanecia identica e o React Query servia o plano em cache
    // — o operador escolhia o palco e a tela nao mudava nada.
    //
    // O catalogo de modelos fica de fora de proposito: ele e do sistema e nao
    // muda com o preset (e tem staleTime infinito justamente por isso).
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: [...PALCO_KEY, 'corte'] });
      void qc.invalidateQueries({ queryKey: [...PALCO_KEY, 'desenho'] });
      void qc.invalidateQueries({ queryKey: shortsDoCorteKey(corteId) });
    },
  });
}

// D-489/D-490: o palco desenhavel. Trocar o arranjo muda a chave; trocar o PRESET do corte, nao:
// ali quem refaz o desenho e a invalidacao por prefixo em `useEscolherPreset`. So se le com tudo
// gravado: a tela muda antes do banco, e viria o palco anterior.
export function usePalcoDoShort(shortId: string | null, modelo: string) {
  const gravando = useIsMutating({ mutationKey: ATUALIZAR_KEY }) > 0;
  return useQuery({
    queryKey: [...PALCO_KEY, 'desenho', shortId, modelo],
    queryFn: () => shortsApi.palcoDoShort(shortId as string),
    enabled: Boolean(shortId) && !gravando,
  });
}

// D-484: o candidato manual entra na mesma lista e nas mesmas contagens, entao
// invalida as duas — a tela de Fires mostra o total por status.
export function useCriarShortManual(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { inicio_seg: number; fim_seg: number; titulo?: string }) =>
      shortsApi.criarManual(corteId, { ...body, bruto_da_janela: brutoNaTela(qc, corteId) }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: shortsDoCorteKey(corteId) });
      void qc.invalidateQueries({ queryKey: FIRES_KEY });
    },
  });
}

/**
 * D-565: pede as variacoes do gancho da abertura.
 *
 * NAO invalida a lista de shorts, porque nada foi gravado — as variacoes vivem
 * no resultado da mutation ate o operador clicar numa. Invalidar aqui seria
 * pedir de volta um dado que nao mudou, e piscaria a tela sem motivo.
 */
export function useSugerirGanchos() {
  return useMutation({
    mutationFn: ({ shortId, provider }: { shortId: string; provider: ProviderIA }) =>
      shortsApi.sugerirGanchos(shortId, provider),
  });
}

/** D-565 (onda 3): o texto de publicacao gravado deste short. */
export function usePostDoShort(shortId: string, habilitado = true) {
  const qc = useQueryClient();
  return useQuery({
    queryKey: postDoShortKey(shortId),
    queryFn: () => lerPost(qc, shortId),
    enabled: habilitado,
    refetchInterval: (q) => (q.state.data?.escrevendo ? 2000 : false),
    refetchIntervalInBackground: true,
  });
}

// Pede o post a IA. Diferente do gerador de ganchos, este GRAVA: a resposta substitui o
// cache em vez de viver so no resultado da mutation.
export function useGerarPost(shortId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationKey: gerarPostKey(shortId),
    mutationFn: (provider?: ProviderIA) => shortsApi.gerarPost(shortId, provider),
    onSuccess: (post) => guardarPost(qc, shortId, post),
  });
}

/** A edicao manual do operador. */
export function useAtualizarPost(shortId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: AtualizarPostBody) => shortsApi.atualizarPost(shortId, body),
    onSuccess: (post) => guardarPost(qc, shortId, post),
  });
}

/** D-565 (onda 4): o quadro de capa gravado, e o instante sugerido. */
export function useCapaDoShort(shortId: string, habilitado = true) {
  return useQuery({
    queryKey: capaDoShortKey(shortId),
    queryFn: () => shortsApi.obterCapa(shortId),
    enabled: habilitado,
  });
}

/**
 * Tira o quadro e grava. A resposta NAO substitui o cache inteiro: ela traz so
 * o que mudou (caminho e instante), e sobrescrever apagaria `duracao_seg` e
 * `gancho_ate_seg`, que a regua usa — a tela ficaria sem escala depois do
 * primeiro clique.
 */
export function useGerarCapa(shortId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: GerarCapaBody) => shortsApi.gerarCapa(shortId, body),
    onSuccess: (parcial) => {
      qc.setQueryData<CapaDoShortApi>(capaDoShortKey(shortId), (antigo) => antigo && { ...antigo, ...parcial });
      relerAvisoDaCapa(qc);
    },
  });
}

/**
 * D-581: o prompt da capa ja gravado. Query separada da mutation porque escrever custa uma chamada de IA de minutos, e abrir o modal nao pode
 * dispara-la. A tela le o gravado ao abrir; escrever e um clique.
 */
export function usePromptDaCapa(shortId: string, habilitado = true) {
  return useQuery({
    queryKey: promptDaCapaKey(shortId),
    queryFn: () => shortsApi.obterPromptDaCapa(shortId),
    enabled: habilitado,
  });
}

/**
 * D-581: pede o prompt ao capista.
 *
 * O resultado entra no cache na hora — igual as variacoes do gancho depois da
 * D-573. A chamada leva minutos, e esperar o refetch para o texto aparecer
 * faria o operador achar que o botao nao fez nada.
 */
export function useGerarPromptDaCapa(shortId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (provider?: ProviderIA) =>
      shortsApi.gerarPromptDaCapa(shortId, provider),
    onSuccess: (dados) => qc.setQueryData(promptDaCapaKey(shortId), { ...dados, impedimento: '' }),
  });
}

/** D-581: sobe a arte desenhada como capa. Ela substitui o quadro do video. */
export function useSubirArteDaCapa(shortId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (arquivo: File) => shortsApi.subirArteDaCapa(shortId, arquivo),
    onSuccess: (parcial) => {
      qc.setQueryData<CapaDoShortApi>(capaDoShortKey(shortId), (antigo) => antigo && { ...antigo, ...parcial });
      relerAvisoDaCapa(qc);
    },
  });
}

/**
 * D-477: pede ao detector para enquadrar o trecho pelo rosto.
 *
 * O foco volta JA gravado, entao invalidar a lista basta. O veredito fica no
 * resultado da mutation e a tela o mostra — inclusive o "nao achei", que sem
 * texto na tela seria indistinguivel de um botao quebrado.
 */
export function useEnquadrarPeloRosto(corteId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (shortId: string) => shortsApi.enquadrarPeloRosto(shortId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: shortsDoCorteKey(corteId) });
      void qc.invalidateQueries({ queryKey: [...PALCO_KEY, 'desenho'] });
    },
  });
}
