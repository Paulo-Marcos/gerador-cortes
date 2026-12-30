import { api, dados, type Schema } from '@/shared/api';
// RN-86: os horários sugeridos por rede. Arquivo próprio porque só lê; o que grava está em
// `escalonamento.ts`.

export type SugestaoDoDestino = Schema<'SugestaoDoDestino'>;
export type DesempenhoDoCanal = Schema<'DesempenhoDoCanal'>;
export type ResultadoDaFaixa = Schema<'ResultadoDaFaixa'>;

export const sugestoesApi = {
  ver: () => dados(api.GET('/api/editorial-skills/escalonamento/sugestoes')),
};
