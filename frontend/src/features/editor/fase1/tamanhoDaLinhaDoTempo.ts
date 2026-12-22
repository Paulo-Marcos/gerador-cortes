import { useLayoutEffect, useRef, useState } from 'react';
import type { ImperativePanelHandle, PanelProps } from 'react-resizable-panels';

// O tamanho que o operador escolheu para a linha do tempo, separado do piso.
//
// O piso (pisoDaLinhaDoTempo) sobe e desce com a janela e com os alertas do corte. A
// biblioteca aumenta o painel quando o mínimo sobe, mas não o devolve quando ele desce, e
// o `autoSaveId` gravava o aumento por cima do arrasto: passar por um corte com alerta
// encolhia o player de vez. Aqui só o arrasto conta como escolha e se guarda; o piso
// manda na tela enquanto for maior que ela.

const CHAVE = 'editor-fase1-linha-do-tempo';

/** A biblioteca arredonda os tamanhos: menos que isto é o mesmo tamanho. */
const FOLGA_EM_PERCENTUAL = 0.05;

function lerEscolhido(): number | null {
  try {
    const tamanho = Number(localStorage.getItem(CHAVE));
    return tamanho > 0 && tamanho < 100 ? tamanho : null;
  } catch {
    return null; // sem localStorage vale só nesta visita
  }
}

function guardarEscolhido(tamanho: number) {
  try {
    localStorage.setItem(CHAVE, String(tamanho));
  } catch {
    // idem
  }
}

/** As props que põem o painel no tamanho escolhido, ou no piso enquanto ele for maior. */
export function useTamanhoDaLinhaDoTempo(padrao: number, piso: number) {
  const painelRef = useRef<ImperativePanelHandle>(null);
  const [inicial] = useState(() => lerEscolhido() ?? padrao);
  const escolhidoRef = useRef(inicial);
  const pisoRef = useRef(piso);
  pisoRef.current = piso;
  const pisoAplicadoRef = useRef(piso);

  useLayoutEffect(() => {
    // Na montagem o grupo ainda não tem layout, e o painel já nasce no tamanho escolhido.
    if (pisoAplicadoRef.current === piso) return;
    pisoAplicadoRef.current = piso;
    painelRef.current?.resize(Math.max(escolhidoRef.current, piso));
  }, [piso]);

  const aoRedimensionar: PanelProps['onResize'] = (tamanho, anterior) => {
    const imposto = Math.max(escolhidoRef.current, pisoRef.current);
    if (anterior === undefined || Math.abs(tamanho - imposto) < FOLGA_EM_PERCENTUAL) return;
    escolhidoRef.current = tamanho;
    guardarEscolhido(tamanho);
  };

  return { ref: painelRef, defaultSize: inicial, onResize: aoRedimensionar };
}
