import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ToastProvider, useToast } from '@/components/ui/toaster';
import { assentar, montarComElementos } from './domDeElementos';

// O motivo de uma falha que cancelou o gesto tem de ficar o bastante para ser lido:
// "Nada foi apagado: …" diz qual passagem impediu e o que fazer, e sumia em 3,2 s.

const MOTIVO =
  'Nada foi apagado: não deu para guardar o vídeo da passagem 00:00:32 → 00:01:01. ' +
  'Confira o espaço em disco e tente de novo, ou tire a passagem do tema.';

let avisar: ReturnType<typeof useToast>['notify'];
let tela: ReturnType<typeof montarComElementos>;

function Tela() {
  avisar = useToast().notify;
  return null;
}
const avisos = () => tela.achar((n) => ['alert', 'status'].includes(String(n.props?.role))).length;
async function mostrar(...args: Parameters<typeof avisar>) {
  avisar(...args);
  await assentar();
  expect(avisos()).toBe(1);
}

/** Os relógios que os avisos armaram: aqui o tempo só passa quando o teste manda. */
let relogios: { vencer: () => void; ms: number }[];

beforeEach(async () => {
  tela = montarComElementos(<ToastProvider><Tela /></ToastProvider>);
  await assentar();
  relogios = [];
  const deVerdade = window.setTimeout;
  vi.spyOn(window, 'setTimeout').mockImplementation(((vencer: () => void, ms: number) => {
    if (ms < 500) return deVerdade(vencer, ms); // os do React e do `assentar`
    relogios.push({ vencer, ms });
    return 0;
  }) as unknown as typeof window.setTimeout);
});
afterEach(async () => {
  vi.restoreAllMocks();
  await tela.limpar();
});

it('o erro longo fica até o operador fechar', async () => {
  await mostrar(MOTIVO, { tone: 'error' });
  expect(relogios).toEqual([]);
  const [fechar] = tela.achar((n) => n.props?.['aria-label'] === 'Fechar aviso');
  await tela.disparar(fechar, 'onClick');
  await assentar();
  expect(avisos()).toBe(0);
});

it('repetir o gesto não empilha o mesmo erro', async () => {
  await mostrar(MOTIVO, { tone: 'error' });
  await mostrar(MOTIVO, { tone: 'error' });
});

it('erros longos diferentes param em três, e sai o mais antigo', async () => {
  for (const n of [1, 2, 3, 4]) avisar(`${n}. ${MOTIVO}`, { tone: 'error' });
  avisar('Salvo.');
  await assentar();
  expect(avisos()).toBe(4);
  expect(tela.texto()).not.toContain('1. Nada');
  expect(tela.texto()).toContain('4. Nada');
  expect(tela.texto()).toContain('Salvo.');
});

it.each([
  ['o erro curto', 'Não deu para limpar a live.', { tone: 'error' as const }, 3200],
  ['o texto longo que não é erro', MOTIVO, { tone: 'success' as const }, 3200],
  ['o erro com duração pedida pela tela', MOTIVO, { tone: 'error' as const, duracaoMs: 1000 }, 1000],
])('%s some sozinho, como antes', async (_, mensagem, opcoes, ms) => {
  await mostrar(mensagem, opcoes);
  expect(relogios.map((r) => r.ms)).toEqual([ms]);
  relogios[0].vencer();
  await assentar();
  expect(avisos()).toBe(0);
});
