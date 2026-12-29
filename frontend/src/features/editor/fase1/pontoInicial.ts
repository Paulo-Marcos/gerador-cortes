import { createContext, useContext } from 'react';

/** D-1344: onde o vídeo abre, no tempo da live, quando a tela foi aberta para ver um ponto.
 *  Vale mesmo fora do corte: o motivo pode estar num pedaço que o ajuste deixou de fora.
 *  Por contexto porque só o player o usa, e entre ele e o endereço há três componentes. */
const PontoInicial = createContext<number | undefined>(undefined);

export const PontoInicialDoVideo = PontoInicial.Provider;
export const usePontoInicial = () => useContext(PontoInicial);
