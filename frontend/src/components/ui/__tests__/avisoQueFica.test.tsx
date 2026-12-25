import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ToastProvider, useToast } from '@/components/ui/toaster';
import { assentar, montarComElementos } from './domDeElementos';

// Todo erro fica até o operador fechar, seja qual for o tamanho; e a tela pode pedir o
// mesmo para um aviso que não é erro (`duracaoMs: null`).

let avisar: ReturnType<typeof useToast>['notify'];
let tela: ReturnType<typeof montarComElementos>;
let relogios: number[];

function Tela() {
  avisar = useToast().notify;
  return null;
}
const avisos = () => tela.achar((n) => ['alert', 'status'].includes(String(n.props?.role))).length;

beforeEach(async () => {
  tela = montarComElementos(<ToastProvider><Tela /></ToastProvider>);
  await assentar();
  relogios = [];
  const deVerdade = window.setTimeout;
  vi.spyOn(window, 'setTimeout').mockImplementation(((vencer: () => void, ms: number) => {
    if (ms < 500) return deVerdade(vencer, ms); // os do React e do `assentar`
    relogios.push(ms);
    return 0;
  }) as unknown as typeof window.setTimeout);
});
afterEach(async () => {
  vi.restoreAllMocks();
  await tela.limpar();
});

it.each([
  ['o erro curto', { tone: 'error' as const }],
  ['o aviso que a tela pediu para ficar', { tone: 'success' as const, duracaoMs: null }],
])('%s fica até o operador fechar', async (_, opcoes) => {
  avisar('Não deu para limpar a live.', opcoes);
  await assentar();
  expect(avisos()).toBe(1);
  expect(relogios).toEqual([]);
  const [fechar] = tela.achar((n) => n.props?.['aria-label'] === 'Fechar aviso');
  await tela.disparar(fechar, 'onClick');
  await assentar();
  expect(avisos()).toBe(0);
});

it('o erro que chega não tira o aviso comum que já estava na tela', async () => {
  avisar('Corte riscado.');
  for (const n of [1, 2, 3, 4]) avisar(`Erro ${n}`, { tone: 'error' });
  await assentar();
  expect(tela.texto()).toContain('Corte riscado.');
  expect(tela.texto()).not.toContain('Erro 1');
  expect(avisos()).toBe(4);
});
