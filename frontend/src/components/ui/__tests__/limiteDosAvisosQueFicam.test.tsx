import { afterEach, beforeEach, expect, it } from 'vitest';
import { ToastProvider, useToast } from '@/components/ui/toaster';
import { assentar, montarComElementos } from './domDeElementos';

// Cabem três avisos sem relógio na tela, e o repetido não conta duas vezes.

let avisar: ReturnType<typeof useToast>['notify'];
let tela: ReturnType<typeof montarComElementos>;

function Tela() {
  avisar = useToast().notify;
  return null;
}
const avisos = () => tela.achar((n) => ['alert', 'status'].includes(String(n.props?.role))).length;

beforeEach(async () => {
  tela = montarComElementos(<ToastProvider><Tela /></ToastProvider>);
  await assentar();
});
afterEach(() => tela.limpar());

it('os que ficam dividem o limite de três, erro ou não', async () => {
  const [perdida, erro] = [{ duracaoMs: null }, { tone: 'error' as const }];
  avisar('Passagem sem vídeo.', perdida);
  avisar('Erro 1', erro);
  avisar('Erro 2', erro);
  await assentar();
  expect(avisos()).toBe(3);
  avisar('Erro 3', erro);
  await assentar();
  expect(avisos()).toBe(3);
  expect(tela.texto()).not.toContain('Passagem sem vídeo.');
});

it('a mesma falha em dois cortes são dois avisos', async () => {
  for (const title of ['Corte #1.', 'Corte #2.', 'Corte #2.']) avisar('Falhou.', { title, tone: 'error' });
  await assentar();
  expect(avisos()).toBe(2);
});
