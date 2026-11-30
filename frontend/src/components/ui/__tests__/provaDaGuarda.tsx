import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { assentar, montarComElementos } from './domDeElementos';

// D-1208: as quatro provas de todo diálogo ligado ao descarte — intocado sai direto;
// mexido pergunta; "Continuar editando" mantém o que se digitou; "Descartar" sai.
// O diálogo é o de verdade; quem usa este apoio troca só o Radix e a rede.

export type Tela = ReturnType<typeof montarComElementos>;

export function clienteSemRede(semear: (qc: QueryClient) => void = () => {}) {
  const qc = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
  semear(qc);
  return qc;
}

export async function montarDialogo(no: ReactNode, qc: QueryClient = clienteSemRede()) {
  const tela = montarComElementos(
    <QueryClientProvider client={qc}>
      <ToastProvider>{no}</ToastProvider>
    </QueryClientProvider>,
  );
  await assentar();
  return tela;
}

export const botaoX = (tela: Tela) => tela.achar((n) => n.props['aria-label'] === 'Fechar' && n.nodeName === 'BUTTON')[0];
export const fecharNoX = (tela: Tela) => tela.disparar(botaoX(tela), 'onClick');
export const campo = (tela: Tela, nome: string) => tela.achar((n) => n.props.name === nome)[0];
export const marcar = (tela: Tela, nome: string, ligado: boolean) =>
  tela.disparar(campo(tela, nome), 'onChange', { target: { checked: ligado } });
export const perguntou = (tela: Tela) => tela.texto().includes('Descartar alterações?');

export interface CasoDeDescarte {
  /** Recebe o `onClose` do diálogo. */
  dialogo: (fechar: () => void) => ReactNode;
  semear?: (qc: QueryClient) => void;
  mexer: (tela: Tela) => Promise<unknown>;
  /** O que a tela mostra do que foi mexido, e o valor esperado depois de mexer. */
  valor: (tela: Tela) => unknown;
  mexido: unknown;
  /** A saída pelo operador; sem ela, o X. */
  sair?: (tela: Tela) => Promise<unknown>;
}

export function provarDescarte(nome: string, caso: CasoDeDescarte) {
  describe(`descarte · ${nome} (D-1208)`, () => {
    let tela: Tela | undefined;
    const fechou = vi.fn();
    const sair = (t: Tela) => (caso.sair ?? fecharNoX)(t);
    const abrir = async () => {
      tela = await montarDialogo(caso.dialogo(fechou), clienteSemRede(caso.semear));
      return tela;
    };
    afterEach(async () => {
      await tela?.limpar();
      tela = undefined;
      fechou.mockReset();
    });

    it('sem alteração, fecha direto', async () => {
      const t = await abrir();
      await sair(t);
      expect(perguntou(t)).toBe(false);
      expect(fechou).toHaveBeenCalledOnce();
    });

    it('com alteração, pergunta; "Continuar editando" mantém o que foi mexido', async () => {
      const t = await abrir();
      await caso.mexer(t);
      await sair(t);
      expect(perguntou(t)).toBe(true);
      expect(fechou).not.toHaveBeenCalled();

      await t.disparar(t.botao('Continuar editando'), 'onClick');
      await assentar();
      expect(perguntou(t)).toBe(false);
      expect(fechou).not.toHaveBeenCalled();
      expect(caso.valor(t)).toEqual(caso.mexido);
    });

    it('"Descartar" fecha', async () => {
      const t = await abrir();
      await caso.mexer(t);
      await sair(t);
      await t.disparar(t.botao('Descartar'), 'onClick');

      expect(perguntou(t)).toBe(false);
      expect(fechou).toHaveBeenCalledOnce();
    });
  });
}
