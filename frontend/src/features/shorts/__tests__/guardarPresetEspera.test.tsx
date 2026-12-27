import { afterEach, describe, expect, it, vi } from 'vitest';
import { campo, clienteSemRede, montarDialogo, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { useFotoDoPalco } from '../fotoDoPalco';
import { PresetsDoPalco } from '../PresetsDoPalco';
import type { PlanoDesenhavel, ShortSugerido } from '../shortsApi';

// Trocar o preset de recortes do trecho muda as regiões que o preset vai guardar, e elas só
// chegam depois da gravação e da releitura do plano. Antes disso o preset novo levaria as antigas.

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));

const comRecortes = { palco_preset: 'p9', arranjo_palco: '', recortes_palco: {}, ajustes_palco: {} } as unknown as ShortSugerido;
const planoAntigo = { regioes: { pessoa: { x: 1, y: 2, w: 3, h: 4 } } } as unknown as PlanoDesenhavel;

function Lista({ ocupado, relendo }: { ocupado: boolean; relendo: boolean }) {
  const foto = useFotoDoPalco('c1', comRecortes, planoAntigo, { isFetching: relendo, isError: false });
  return <PresetsDoPalco comoEstaHoje={foto.tirar} fotoPronta={foto.pronta} onAplicar={() => undefined} ocupado={ocupado} />;
}

describe('guardar um preset logo depois de trocar os recortes do trecho', () => {
  let tela: Tela;
  afterEach(() => tela.limpar());

  it.each([
    ['com a troca ainda gravando, espera', true, false, true],
    ['com o plano antigo na tela e o novo a caminho, espera', false, true, true],
    ['com o plano em dia, libera', false, false, false],
  ])('%s', async (_, ocupado, relendo, travado) => {
    tela = await montarDialogo(<Lista ocupado={ocupado} relendo={relendo} />, clienteSemRede((qc) => {
      qc.setQueryData(['layout-presets', 'palco_short'], [{ id: 'p1', nome: 'Meu', tipo: 'palco_short', payload: {} }]);
      qc.setQueryData(['shorts', 'palco-padrao', 'c1'], { palco_padrao: '' });
    }));
    await tela.disparar(campo(tela, 'nome'), 'onChange', { target: { value: 'Novo' } });
    expect(Boolean(tela.botao('Salvar').props.disabled)).toBe(travado);
    expect(Boolean(tela.botao('regravar').props.disabled)).toBe(travado);
  });
});
