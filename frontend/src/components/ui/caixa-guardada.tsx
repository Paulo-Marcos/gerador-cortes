import * as React from 'react';
import { ProvedorDaGuarda, useGuardaDeDescarte } from '@/components/ui/dialog';

// D-1208: a guarda de descarte para a caixa que desenha o próprio `role="dialog"` (o
// posicionamento e os metadados do corte), fora do `Dialog`. A pergunta é a da D-1197.

/**
 * `pedir` é a saída pelo operador (Esc, clique fora, X): com alteração pendente, pergunta.
 * Enquanto pergunta, a caixa não pede de novo — a tecla é da confirmação.
 */
export function useSaidaDaCaixa(sair: () => void, pendenteDoDono?: boolean) {
  const guarda = useGuardaDeDescarte(pendenteDoDono);
  return {
    ...guarda,
    pedir: () => {
      if (!guarda.perguntando) guarda.pedirSaida(sair);
    },
  };
}

/** A `div` da caixa: recebe as pendências do miolo e desenha a pergunta dentro dela. */
export function CaixaGuardada({
  saida,
  children,
  ...div
}: React.ComponentProps<'div'> & { saida: ReturnType<typeof useSaidaDaCaixa> }) {
  return (
    <ProvedorDaGuarda value={saida.declarar}>
      <div {...div}>
        {children}
        {saida.confirmacao}
      </div>
    </ProvedorDaGuarda>
  );
}
