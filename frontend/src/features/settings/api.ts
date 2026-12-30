import type { LogLevel } from '@/types/models';
import { api, dados, type Schema } from '@/shared/api';

// Os ajustes do app (D-191: no banco, por canal). D-722: saiu de lib/api.ts para a feature,
// sobre o cliente gerado. Editor, revisão final, pós-produção e dois hooks
// também leem os ajustes, e importam daqui.

export type AtualizarSettingsBody = Schema<'UpdateAppSettingsRequest'>;
export type Navegador = Schema<'NavegadorDoRobo'>['navegador'];
export type RoboDoStudio = Schema<'RoboDoStudio'>;
export type ContaDoDestino = Schema<'ContaDoDestino'>;
export type DesempenhoDosReels = Schema<'DesempenhoDosReels'>;
export type PapelModelo = Schema<'PapelModeloResponse'>;
export type IaDaEtapa = Schema<'IaDaEtapaResponse'>;
export type ModelosDisponiveis = Schema<'ModelosDisponiveisResponse'>;

export const settingsApi = {
  obterSettings: () => dados(api.GET('/api/settings')),

  /** Aceita só o nível de log (chamadores antigos) ou os campos a mudar. */
  atualizarSettings: (body: LogLevel | AtualizarSettingsBody) =>
    dados(
      api.PUT('/api/settings', {
        body: typeof body === 'string' ? { log_level: body } : body,
      }),
    ),

  /** D-832: Chrome ou Edge para o robô do TikTok e do Instagram, no canal ativo. */
  obterNavegadorDoRobo: () => dados(api.GET('/api/channels/ativo/navegador-do-robo')),
  escolherNavegadorDoRobo: (navegador: Navegador) =>
    dados(api.PUT('/api/channels/ativo/navegador-do-robo', { body: { navegador } })),

  /** D-895: o que o robô do YouTube Studio faz depois do upload, no canal ativo. */
  obterRoboDoStudio: () => dados(api.GET('/api/channels/ativo/robo-do-studio')),
  gravarRoboDoStudio: (body: RoboDoStudio) =>
    dados(api.PUT('/api/channels/ativo/robo-do-studio', { body })),

  /** D-980: a conta em que cada destino publica, aprendida no 1º envio (RN-31). */
  listarContasDosDestinos: () => dados(api.GET('/api/channels/ativo/contas-dos-destinos')),
  esquecerContaDoDestino: (destino: string) =>
    dados(
      api.DELETE('/api/channels/ativo/contas-dos-destinos/{destino}', {
        params: { path: { destino } },
      }),
    ),

  /** RN-87: a leitura diária das views dos Reels da conta do canal. */
  obterDesempenhoDosReels: () => dados(api.GET('/api/desempenho-dos-reels')),
  lerDesempenhoDosReels: () => dados(api.POST('/api/desempenho-dos-reels/ler')),

  /** D-924: que modelo atende cada faixa de IA, no canal ativo. Vazio = padrão. */
  obterModelosIa: () => dados(api.GET('/api/editorial-skills/modelos-ia')),
  gravarModelosIa: (escolhas: Record<string, string>) =>
    dados(api.PUT('/api/editorial-skills/modelos-ia', { body: { escolhas } })),
  /** RN-89: a IA de cada etapa no canal ativo. Vazio = padrão de fábrica. */
  obterIasPorEtapa: () => dados(api.GET('/api/editorial-skills/ias-por-etapa')),
  gravarIasPorEtapa: (escolhas: Record<string, string>) =>
    dados(api.PUT('/api/editorial-skills/ias-por-etapa', { body: { escolhas } })),
  /** RN-90: com a IA da etapa fora, a outra faz o que roda sozinho? */
  gravarATroca: (troca_sozinha: boolean) =>
    dados(api.PUT('/api/editorial-skills/ias-por-etapa', { body: { escolhas: {}, troca_sozinha } })),
  /** Pergunta ao `agy` e à API do Gemini: leva alguns segundos. */
  listarModelosDisponiveis: () => dados(api.GET('/api/editorial-skills/modelos-ia/disponiveis')),
};
