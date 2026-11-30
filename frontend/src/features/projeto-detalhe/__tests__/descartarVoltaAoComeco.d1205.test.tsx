import { useState, type ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { campo, clienteSemRede, fecharNoX, montarDialogo, perguntou, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import { agendaKey } from '@/features/shorts/useAgendaDoLote';
import type { StatusExportCorte } from '@/types/models';
import { PublicarMassaModal } from '../PublicarMassaModal';
import { PublicarTiktokModal } from '../PublicarTiktokModal';

// D-1205 (2ª rodada da auditoria): "Descartar" tem de descartar DE FATO. Estes modais da
// tela da live ficam montados: o que não voltar ao começo reaparece na próxima abertura.

// Nada de rede: um teste de tela nunca fala com um backend que esteja de pé.
vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('../useHorarioSugerido', () => ({
  // A janela do canal responde na abertura (D-1022): a data já vem marcada.
  useDataDoAvulso: () => {
    const [valor, setValor] = useState('2026-12-01T18:00');
    return [valor, setValor, (ligar: boolean) => setValor(ligar ? '2026-12-01T18:00' : '')];
  },
}));

const corte = {
  corte_id: 'c1',
  numero: 1,
  titulo: 'Um corte',
  youtube_url_publicado: null,
  tiktok_publicado_em: null,
  tem_video_final: true,
  thumbnail_path: null,
} as unknown as StatusExportCorte;

function Montado({ modal }: { modal: (aberto: boolean, fechar: () => void) => ReactNode }) {
  const [aberto, setAberto] = useState(true);
  return (
    <>
      <button type="button" onClick={() => setAberto(true)}>
        reabrir
      </button>
      {modal(aberto, () => setAberto(false))}
    </>
  );
}

let tela: Tela;
afterEach(async () => {
  await tela.limpar();
});

const fechar = async () => {
  await fecharNoX(tela);
  await assentar();
};
const descartar = async () => {
  await fechar();
  expect(perguntou(tela)).toBe(true);
  await tela.disparar(tela.botao('Descartar'), 'onClick');
  await assentar();
};
const reabrir = async () => {
  await tela.disparar(tela.botao('reabrir'), 'onClick');
  await assentar();
};
const botaoDe = (rotulo: string) =>
  tela.achar((n) => n.nodeName === 'BUTTON' && n.props['aria-label'] === rotulo)[0];

const linha = {
  alvo_tipo: 'corte',
  alvo_id: 'c1',
  plataforma: 'youtube',
  agendar_para: '2026-12-05T18:00',
  intensidade: 'forte',
  motivo: '',
};

describe('publicar em massa: "Descartar" volta ao começo (D-1205)', () => {
  const abrir = async () => {
    tela = await montarDialogo(
      <Montado modal={(aberto, aoFechar) => <PublicarMassaModal open={aberto} onClose={aoFechar} projetoId="p1" cortesProntos={[corte]} />} />,
      clienteSemRede((qc) => qc.setQueryData(agendaKey(['corte:c1'], ['youtube']), { itens: [linha] })),
    );
  };

  it('o "Quando" volta a distribuir pela janela do canal', async () => {
    await abrir();
    await tela.disparar(botaoDe('Uma data para tudo'), 'onClick');

    await descartar();
    await reabrir();

    expect(botaoDe('Distribuir pela janela do canal').props['aria-pressed']).toBe(true);
    expect(botaoDe('Uma data para tudo').props['aria-pressed']).toBe(false);
  });

  it('a data trocada numa linha volta à que a janela do canal propôs', async () => {
    await abrir();
    await tela.digitar(campo(tela, 'agendar_para'), '2026-12-06T10:00');

    await descartar();
    await reabrir();

    expect(campo(tela, 'agendar_para').props.value).toBe('2026-12-05T18:00');
  });
});

describe('TikTok horizontal: a marca de "mexi na data" cai ao fechar (D-1205)', () => {
  it('reaberto sem mexer, fecha direto: não há o que perder', async () => {
    tela = await montarDialogo(
      <Montado modal={(aberto, aoFechar) => <PublicarTiktokModal open={aberto} onClose={aoFechar} projetoId="p1" cortes={[corte]} />} />,
    );
    await tela.digitar(campo(tela, 'agendar_para'), '2026-12-03T10:00');
    await descartar();
    await reabrir();

    await fechar();

    expect(perguntou(tela)).toBe(false);
    expect(tela.achar((n) => n.props.role === 'dialog')).toEqual([]);
  });
});
