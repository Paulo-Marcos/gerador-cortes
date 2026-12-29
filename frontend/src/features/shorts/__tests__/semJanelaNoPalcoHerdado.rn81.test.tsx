import { afterEach, expect, it, vi } from 'vitest';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { SemJanelaMarcada } from '../SemPalcoAinda';

// RN-81: sem janela marcada, o conserto é no palco que VALE no corte, e ele pode ser herdado.

let tela: Tela;
afterEach(() => tela.limpar());

it.each([
  ['corte', { palco_padrao: 'p1', herda: { id: '', nome: '', origem: '' } }, 'do corte'],
  ['live', { palco_padrao: '', herda: { id: 'p1', nome: 'Rosto', origem: 'live' } }, 'da live'],
  ['canal', { palco_padrao: '', herda: { id: 'p1', nome: 'Rosto', origem: 'canal' } }, 'do canal'],
])('com o palco vindo de: %s, manda marcar nele', async (_, palco, dono) => {
  const marcar = vi.fn();
  tela = await montarDialogo(
    <SemJanelaMarcada corteId="c1" onMarcar={marcar} />,
    clienteSemRede((c) => c.setQueryData(['shorts', 'palco-padrao', 'c1'], { ...palco, disponiveis: [{ id: 'p1', nome: 'Rosto' }] })),
  );
  expect(tela.texto()).toContain('O palco “Rosto” não tem janela marcada');
  await tela.disparar(tela.botao(`Marcar no palco ${dono}`), 'onClick');
  expect(marcar).toHaveBeenCalledWith('p1');
});
