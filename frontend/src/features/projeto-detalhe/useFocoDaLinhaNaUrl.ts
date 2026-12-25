import { useEffect, useRef } from 'react';
import { useLocation, useSearchParams } from 'react-router-dom';
import { foiEscritaDaTela } from '@/shared/url/useParametrosDaUrl';
import { estaRiscado } from '@/features/editor/riscarCorte';
import type { Corte } from '@/types/models';
import { idDaLinha } from './leituraDoMapa';

// A chegada que já levou o foco. Fora do componente porque a linha remonta: a busca a tira
// da lista e a devolve, com o `?corte=` ainda na URL e o operador digitando.
let ultimaChegada: string | null = null;

// A chegada em que já se viu se o corte pedido está riscado. Fora do componente porque voltar
// à tela a remonta, e o corte riscado depois da chegada não pode trazer os outros de volta.
let chegadaConferida: string | null = null;

// O corte que o Desfazer trouxe de volta e cuja linha ainda não está na tela.
let corteQueVolta: string | null = null;

/**
 * O Desfazer do riscar devolve o foco à linha. Com o riscado fora da lista, a linha que pediu
 * já saiu da página, e a nova só nasce quando a lista recarrega: o recado espera por ela.
 */
export function focarALinhaQueVolta(corteId: string, linhaQuePediu: HTMLElement | null) {
  const saiu = linhaQuePediu?.isConnected === false;
  const linha = saiu ? document.getElementById(idDaLinha(corteId)) : linhaQuePediu;
  corteQueVolta = linha ? null : corteId;
  linha?.focus();
}

/**
 * D-1051: quem volta do Fire chega à live pela linha do corte (`?corte=`), e numa lista
 * longa ela podia estar fora da tela. Com o foco nela, A, R e as setas já valem.
 * Uma vez por chegada: com o foco de volta no meio da digitação, a letra seguinte
 * cairia na linha, e "A" desfaz a aprovação sem confirmar.
 * D-1236: pelo mesmo motivo, URL que a própria tela escreveu (a busca, o "No ar") não é
 * chegada, mesmo trocando a chave da navegação.
 */
export function useFocoDaLinhaNaUrl(corteId: string) {
  const { key: chegada, state } = useLocation();
  const [parametros] = useSearchParams();
  const eAlvo = !foiEscritaDaTela(state) && parametros.get('corte') === corteId;
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!eAlvo || ultimaChegada === chegada) return;
    ultimaChegada = chegada;
    ref.current?.scrollIntoView({ block: 'center' });
    ref.current?.focus({ preventScroll: true });
  }, [eAlvo, chegada]);
  useEffect(() => {
    if (corteQueVolta !== corteId) return;
    corteQueVolta = null;
    // Só pega o foco que ficou solto: quem já está digitando na busca não o perde.
    if (document.activeElement && document.activeElement !== document.body) return;
    ref.current?.scrollIntoView({ block: 'nearest' });
    ref.current?.focus({ preventScroll: true });
  }, [corteId]);
  return ref;
}

/**
 * O link que aponta para um corte riscado (a migalha do Fire, que segue nos Shorts) cairia
 * numa lista sem ele. A chegada mostra os riscados, e a linha pedida recebe o foco ao nascer.
 * Uma vez por chegada: quem risca o corte por onde chegou, ou oculta os riscados, manda.
 */
export function useChegadaNoRiscado(cortes: Corte[] | undefined, aVista: boolean, mostrar: () => void) {
  const { key: chegada, state } = useLocation();
  const [parametros] = useSearchParams();
  useEffect(() => {
    if (!cortes || foiEscritaDaTela(state) || chegadaConferida === chegada) return;
    chegadaConferida = chegada;
    const alvo = cortes.find((c) => c.id === parametros.get('corte'));
    if (aVista || !alvo || !estaRiscado(alvo) || alvo.youtube_url_publicado) return;
    focarALinhaQueVolta(alvo.id, null);
    mostrar();
  });
}
