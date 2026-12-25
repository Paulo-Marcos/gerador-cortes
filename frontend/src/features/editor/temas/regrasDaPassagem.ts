import type { GuardarPassagemRequest, PassagemGuardada } from '../api/temas';
import { hmsParaSeg, segParaHms, validarHms } from '../timeUtils';

// RN-60, do lado da tela: que intervalo vai para o tema e que tema é o digitado.
// Quem decide é o backend; aqui se escreve o rótulo certo antes do clique.

export type AlcanceDaPassagem = 'corte' | 'intervalo';

export interface IntervaloHms {
  inicio: string;
  fim: string;
}

/**
 * O corte inteiro é o que vai do início ao fim dele na live: os trechos a remover e a
 * ordem dos blocos são deste vídeo e não mudam o que se guarda.
 */
export function intervaloDoCorte(corte: { inicio_seg: number; fim_seg: number }): IntervaloHms {
  return { inicio: segParaHms(corte.inicio_seg, true), fim: segParaHms(corte.fim_seg, true) };
}

/** Por que o intervalo digitado não serve; `null` se serve. */
export function motivoDoIntervaloInvalido({ inicio, fim }: IntervaloHms): string | null {
  if (!validarHms(inicio) || !validarHms(fim)) return 'Escreva os tempos como 01:23:45.';
  return hmsParaSeg(fim) <= hmsParaSeg(inicio) ? 'O fim precisa vir depois do início.' : null;
}

/** A mesma comparação do backend (`chave_do_tema`): caixa, acento e espaço não contam. */
function chaveDoTema(nome: string): string {
  return nome.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().trim().replace(/\s+/g, ' ');
}

export function acharTema<T extends { nome: string }>(temas: readonly T[], digitado: string): T | undefined {
  const chave = chaveDoTema(digitado);
  return temas.find((tema) => chaveDoTema(tema.nome) === chave);
}

/** Os temas a oferecer: todos no campo vazio ou já escolhido; senão, os que contêm o digitado. */
export function sugerirTemas<T extends { nome: string }>(temas: readonly T[], digitado: string): T[] {
  if (acharTema(temas, digitado)) return [...temas];
  return temas.filter((tema) => chaveDoTema(tema.nome).includes(chaveDoTema(digitado)));
}

/** O botão diz se vai usar um tema ou criar outro: "Platao" não vira um tema novo calado. */
export function rotuloDeGuardar(temas: readonly { nome: string }[], digitado: string): string {
  const nome = digitado.trim().replace(/\s+/g, ' ');
  if (!nome) return 'Guardar para o tema';
  const existente = acharTema(temas, nome);
  return existente ? `Guardar em “${existente.nome}”` : `Criar “${nome}” e guardar`;
}

export interface PassagemEscrita {
  intervalo: IntervaloHms;
  tema: string;
  anotacao: string;
}

/** O que vai ao backend; `null` enquanto falta o tema ou o intervalo não serve. */
export function pedidoDeGuardar({ intervalo, tema, anotacao }: PassagemEscrita): GuardarPassagemRequest | null {
  if (!tema.trim() || motivoDoIntervaloInvalido(intervalo)) return null;
  return {
    tema: tema.trim(),
    inicio_seg: hmsParaSeg(intervalo.inicio),
    fim_seg: hmsParaSeg(intervalo.fim),
    anotacao: anotacao.trim(),
  };
}

/** O aviso depois de guardar: o repetido não duplica, e a tela conta o que mudou. */
export function avisoDeGuardado(
  { passagem, ja_guardada }: { passagem: Pick<PassagemGuardada, 'tema'>; ja_guardada: boolean },
  anotacao: string,
): string {
  if (!ja_guardada) return `Guardado em “${passagem.tema}”.`;
  const trocou = anotacao ? ' A anotação nova ficou no lugar da antiga.' : '';
  return `Este intervalo já estava em “${passagem.tema}”.${trocou}`;
}
