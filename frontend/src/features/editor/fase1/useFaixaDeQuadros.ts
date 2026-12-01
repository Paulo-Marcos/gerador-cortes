import { useEffect, useState, type RefObject } from 'react';
import { useQuery } from '@tanstack/react-query';
import type WaveSurfer from 'wavesurfer.js';
import { faixaDeQuadrosApi } from '../api/faixaDeQuadros';
import type { VistaDaOnda } from './posicoesDaFaixa';

// D-1159: o que a filmstrip lê de fora — o plano da faixa (API) e a vista da onda
// (wavesurfer). Ficam fora do `Waveform`, que está no teto da catraca de função.

/**
 * O plano da faixa do corte, na versão da janela GRAVADA que a onda está mostrando
 * (`janelaDaOnda` é o endereço dos picos, com a versão da janela). O backend calcula a
 * janela pela borda gravada: chavear pela borda da tela, que muda antes de salvar,
 * guardava o plano antigo sob a chave nova, e salvar não pedia a faixa de novo.
 * Enquanto a nova vem, a anterior continua na tela; cada plano traz o próprio
 * `offset_sec`, então a anterior segue no lugar certo.
 */
export function useFaixaDeQuadros(corteId: string, janelaDaOnda: string) {
  return useQuery({
    queryKey: ['faixa-de-quadros', corteId, janelaDaOnda],
    queryFn: () => faixaDeQuadrosApi.obter(corteId),
    staleTime: Infinity,
    retry: 1,
    placeholderData: (anterior) => anterior,
  });
}

type OndaLegivel = Pick<WaveSurfer, 'getScroll' | 'getWidth' | 'getWrapper' | 'getDuration' | 'on'>;

/** A vista da onda agora: quanto rolou, quanto se vê, a largura desenhada e a duração. */
export function lerVista(onda: OndaLegivel): VistaDaOnda {
  return {
    rolagem: onda.getScroll(),
    larguraVisivel: onda.getWidth(),
    larguraTotal: onda.getWrapper().scrollWidth,
    duracao: onda.getDuration(),
  };
}

const mesmaVista = (a: VistaDaOnda | null, b: VistaDaOnda) =>
  !!a &&
  a.rolagem === b.rolagem &&
  a.larguraVisivel === b.larguraVisivel &&
  a.larguraTotal === b.larguraTotal &&
  a.duracao === b.duracao;

/**
 * Acompanha a vista da onda: rolagem (inclusive o arrasto), zoom e redesenho. Quem rola
 * é o wavesurfer; a faixa só segue, e por isso fica sempre no eixo dela. A vista igual
 * não muda o estado: o React não redesenha a faixa à toa.
 *
 * O "scroll" do wavesurfer sai de qualquer rolagem do contêiner, inclusive a que o
 * editor escreve direto em `scrollLeft` ao recentralizar a agulha depois do zoom
 * (`createScrollStream` no renderer dele): não precisa de outro ouvinte.
 */
export function useVistaDaOnda(ondaRef: RefObject<OndaLegivel | null>, pronta: boolean): VistaDaOnda | null {
  const [vista, setVista] = useState<VistaDaOnda | null>(null);
  useEffect(() => {
    const onda = ondaRef.current;
    if (!pronta || !onda) return;
    const medir = () => {
      const nova = lerVista(onda);
      setVista((atual) => (mesmaVista(atual, nova) ? atual : nova));
    };
    medir();
    const desligar = [onda.on('scroll', medir), onda.on('zoom', medir), onda.on('redrawcomplete', medir)];
    return () => desligar.forEach((desliga) => desliga());
  }, [ondaRef, pronta]);
  return vista;
}
