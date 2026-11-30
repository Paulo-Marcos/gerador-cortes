import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { campo, fecharNoX, marcar, montarDialogo, perguntou, provarDescarte } from '@/components/ui/__tests__/provaDaGuarda';
import { assentar } from '@/components/ui/__tests__/domDeElementos';
import type { StatusExportCorte } from '@/types/models';
import { AnaliseIaModal } from '../AnaliseIaModal';
import { EnviarAoYoutubeDialog, InformarLinkDialog } from '../DialogosDaLinha';
import { PublicarMassaModal } from '../PublicarMassaModal';
import { PublicarTiktokModal } from '../PublicarTiktokModal';

// D-1208: os diálogos da tela da live com campo. Intocados, fecham direto; mexidos, perguntam.

// Nada de rede: um teste de tela nunca fala com um backend que esteja de pé.
vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
});

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/components/ui/tooltip', () => ({ Tooltip: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
vi.mock('../BotaoAnalisarLive', () => ({ BotaoAnalisarLive: () => null }));
vi.mock('../useAcaoDeAnalisar', () => ({ useAcaoDeAnalisar: () => ({}) }));
vi.mock('../PartesDaLinha', () => ({ useCapaQueCarrega: () => ({ src: undefined, aoFalhar: () => undefined }) }));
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
const semNada = () => undefined;

function EnviarAoYoutube({ fechar }: { fechar: () => void }) {
  const [quando, setQuando] = useState('2026-12-01T12:00');
  return (
    <EnviarAoYoutubeDialog
      corte={corte}
      canal={undefined}
      capa={undefined}
      agendarEm={quando}
      setAgendarEm={setQuando}
      aoFechar={fechar}
      aoEnviar={semNada}
    />
  );
}

provarDescarte('enviar ao YouTube (a data que o operador põe)', {
  dialogo: (fechar) => <EnviarAoYoutube fechar={fechar} />,
  mexer: (t) => t.digitar(campo(t, 'agendar-em'), '2026-12-02T09:00'),
  valor: (t) => campo(t, 'agendar-em').props.value,
  mexido: '2026-12-02T09:00',
});

function InformarLink({ fechar }: { fechar: () => void }) {
  const [link, setLink] = useState('');
  return <InformarLinkDialog corte={corte} link={link} setLink={setLink} aoFechar={fechar} aoConfirmar={semNada} />;
}

provarDescarte('informar o link publicado', {
  dialogo: (fechar) => <InformarLink fechar={fechar} />,
  mexer: (t) => t.digitar(campo(t, 'link-do-youtube'), 'https://youtu.be/abc'),
  valor: (t) => campo(t, 'link-do-youtube').props.value,
  mexido: 'https://youtu.be/abc',
});

provarDescarte('publicar em massa (a quantidade)', {
  dialogo: (fechar) => <PublicarMassaModal open onClose={fechar} projetoId="p1" cortesProntos={[corte, { ...corte, corte_id: 'c2' }]} />,
  mexer: (t) => t.digitar(campo(t, 'quantidade'), '1'),
  valor: (t) => campo(t, 'quantidade').props.value,
  mexido: 1,
});

const tiktok = (fechar: () => void) => <PublicarTiktokModal open onClose={fechar} projetoId="p1" cortes={[corte]} />;

provarDescarte('TikTok horizontal (publicar sozinho desligado)', {
  dialogo: tiktok,
  mexer: (t) => marcar(t, 'publicar_sozinho', false),
  valor: (t) => campo(t, 'publicar_sozinho').props.checked,
  mexido: false,
});

provarDescarte('TikTok horizontal (a data dos avulsos)', {
  dialogo: tiktok,
  mexer: (t) => t.digitar(campo(t, 'agendar_para'), '2026-12-03T10:00'),
  valor: (t) => campo(t, 'agendar_para').props.value,
  mexido: '2026-12-03T10:00',
});

provarDescarte('TikTok horizontal (quantos o lote leva)', {
  dialogo: tiktok,
  mexer: (t) => t.digitar(campo(t, 'quantidade'), '1'),
  valor: (t) => campo(t, 'quantidade').props.value,
  mexido: 1,
});

const analise = (fechar: () => void) => (
  <AnaliseIaModal open onClose={fechar} projetoId="p1" duracaoSegundos={3600} totalCortesExistentes={0} />
);

provarDescarte('Análise IA (os nomes dos falantes)', {
  dialogo: analise,
  semear: (qc) => qc.setQueryData(['projeto', 'p1', 'falantes'], { falantes: { SPEAKER_00: { nome: '', is_canal: false } } }),
  mexer: (t) => t.digitar(campo(t, 'nome'), 'Pedro'),
  valor: (t) => campo(t, 'nome').props.value,
  mexido: 'Pedro',
});

describe('Análise IA: o intervalo e o JSON ficam na caixa fechada (D-746), sem pergunta', () => {
  it('mexer no intervalo e fechar não pergunta, e reabrir traz o que estava lá', async () => {
    function Alterna() {
      const [aberto, setAberto] = useState(true);
      return (
        <>
          <button type="button" onClick={() => setAberto(true)}>
            reabrir
          </button>
          <AnaliseIaModal open={aberto} onClose={() => setAberto(false)} projetoId="p1" duracaoSegundos={3600} totalCortesExistentes={0} />
        </>
      );
    }
    const tela = await montarDialogo(<Alterna />);
    await tela.disparar(tela.achar((n) => n.nodeName === 'BUTTON' && n.textContent.startsWith('Cortes em intervalo'))[0], 'onClick');
    await tela.digitar(campo(tela, 'fim_hms'), '00:22:00');

    await fecharNoX(tela);
    expect(perguntou(tela)).toBe(false);
    await tela.disparar(tela.botao('reabrir'), 'onClick');
    await assentar();

    expect(campo(tela, 'fim_hms').props.value).toBe('00:22:00');
    await tela.limpar();
  });
});
