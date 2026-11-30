import { useState } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { CampoNumero } from '../ControlesDoPalco';
import { Dialog, useAlteracaoPendente } from '@/components/ui/dialog';
import type { No } from '@/components/ui/__tests__/domDeElementos';
import { campo, montarDialogo, perguntou, type Tela } from '@/components/ui/__tests__/provaDaGuarda';

// D-1208: há campo que só entrega o valor ao perder o foco (o número do palco; os textos
// de metadados, que salvam ao sair do campo). No X e no clique fora o foco sai antes; no
// Esc ele fica no campo, e a caixa fechava calada, com o digitado perdido. Medido no
// navegador: no padrão do short, trocar o contorno e apertar Esc fechava sem perguntar.

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));

const fechou = vi.fn();
const gravou = vi.fn();

/** O número do palco de verdade, num formulário que declara o que mudou. */
function Palco() {
  const [contorno, setContorno] = useState(32);
  useAlteracaoPendente(contorno !== 32);
  return <CampoNumero id="contorno" campo="contorno" rotulo="Contorno" valor={contorno} min={0} max={60} unidade="px" onMudar={setContorno} />;
}

let tela: Tela;
afterEach(async () => {
  await tela.limpar();
  fechou.mockReset();
  gravou.mockReset();
});

/** O navegador: o campo está com o foco, e `blur()` chama o `onBlur` dele. */
function focar(no: No) {
  const focos: string[] = [];
  Object.assign(no, {
    blur: () => {
      focos.push('saiu');
      (no.props.onBlur as (() => void) | undefined)?.();
    },
    focus: () => focos.push('voltou'),
  });
  (globalThis.document as unknown as { activeElement: unknown }).activeElement = no;
  return focos;
}

const apertarEsc = () => tela.disparar(tela.achar((n) => n.props.role === 'dialog')[0], 'onKeyDown', { key: 'Escape' });

describe('o Esc num campo que confirma ao sair (D-1208)', () => {
  const abrir = async () => {
    tela = await montarDialogo(
      <Dialog open onClose={fechou} title="Palco">
        <Palco />
      </Dialog>,
    );
  };

  it('o número digitado conta: pergunta antes de fechar, e o foco volta ao campo', async () => {
    await abrir();
    await tela.digitar(campo(tela, 'contorno'), '40');
    const focos = focar(campo(tela, 'contorno'));

    await apertarEsc();

    expect(perguntou(tela)).toBe(true);
    expect(fechou).not.toHaveBeenCalled();
    expect(focos).toEqual(['saiu', 'voltou']);
    expect(campo(tela, 'contorno').props.value).toBe(40);
  });

  it('sem nada digitado, o Esc no campo fecha direto', async () => {
    await abrir();
    focar(campo(tela, 'contorno'));
    await apertarEsc();
    expect(perguntou(tela)).toBe(false);
    expect(fechou).toHaveBeenCalledOnce();
  });

  it('o texto que salva ao sair do campo é gravado antes de a caixa fechar', async () => {
    tela = await montarDialogo(
      <Dialog open onClose={fechou} title="Metadados">
        <input name="titulo" onBlur={() => gravou()} />
      </Dialog>,
    );
    focar(campo(tela, 'titulo'));

    await apertarEsc();

    expect(gravou).toHaveBeenCalledOnce();
    expect(fechou).toHaveBeenCalledOnce();
  });
});
