import { afterEach, expect, it, vi } from 'vitest';
import { clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { RostoNoTrecho } from '../RostoNoTrecho';
import type { ShortSugerido } from '../shortsApi';

// Pelo teclado, o Enter muda o interruptor e grava. Com `disabled` durante a gravação, o
// navegador tirava o foco dele e o devolvia ao começo da página.

vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});

let tela: Tela | undefined;
afterEach(async () => {
  await tela?.limpar();
  tela = undefined;
});

async function abrir(ocupado: boolean) {
  const onAcompanhar = vi.fn();
  const nada = () => undefined;
  tela = await montarDialogo(
    <RostoNoTrecho
      short={{ id: 's1', arranjo_palco: '', acompanhar_rosto: true } as unknown as ShortSugerido}
      ocupado={ocupado}
      onAcompanhar={onAcompanhar}
      onEnquadrar={nada}
      enquadrando={false}
      veredito=""
    />,
    clienteSemRede((qc) =>
      qc.setQueryData(['shorts', 'palco', 'desenho', 's1', ''], {
        rosto: { estado: 'no_rosto', motivo: 'A janela está centrada no rosto.' },
        recortes: [],
      }),
    ),
  );
  const interruptor = tela.achar((n) => n.props.role === 'switch')[0];
  await tela.disparar(interruptor, 'onClick');
  return { interruptor, onAcompanhar };
}

it('enquanto grava, o interruptor segue focável e não dispara de novo', async () => {
  const { interruptor, onAcompanhar } = await abrir(true);

  expect(interruptor.props.disabled).toBeFalsy();
  expect(interruptor.props['aria-disabled']).toBe(true);
  expect(onAcompanhar).not.toHaveBeenCalled();
});

it('parado, dispara e não se anuncia desligado', async () => {
  const { interruptor, onAcompanhar } = await abrir(false);

  expect(interruptor.props['aria-disabled']).toBeUndefined();
  expect(onAcompanhar).toHaveBeenCalledExactlyOnceWith(false);
});
