import { useState } from 'react';
import { vi } from 'vitest';
import { campo, marcar, provarDescarte } from '@/components/ui/__tests__/provaDaGuarda';
import { CapaModal } from '../CapaModal';
import { DefinirPalcoDoCanalModal } from '../DefinirPalcoDoCanal';
import { DefinirPalcoModal } from '../DefinirPalcoModal';
import { GanchoModal } from '../GanchoModal';
import { PostModal } from '../PostModal';
import { PresetDoGanchoModal } from '../PresetDoGanchoModal';
import { PresetDoPalcoModal } from '../PresetDoPalcoModal';
import { PublicarEmLoteModal } from '../PublicarEmLoteModal';
import type { ShortSugerido } from '../shortsApi';
import { promptDaCapaKey } from '../useShortsDoCorte';

// D-1208: os diálogos dos shorts com campo. Intocados, fecham direto; mexidos, perguntam.

// Nada de rede: um teste de tela nunca fala com um backend que esteja de pé.
vi.hoisted(() => {
  globalThis.fetch = () => new Promise<Response>(() => {});
  // No node não há janela: o Ctrl+V da capa (D-586) só precisa de onde se inscrever.
  Object.assign(globalThis, { addEventListener: () => {}, removeEventListener: () => {} });
});

vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
// As prévias desenham sobre o vídeo (medidas, canvas): não são o campo que se perde.
vi.mock('../PalcoPrevia', () => ({ PalcoPrevia: () => null }));
vi.mock('../GanchoPrevia', () => ({ GanchoPrevia: () => null }));
vi.mock('../LegendaPrevia', async (original) => ({
  ...(await original<typeof import('../LegendaPrevia')>()),
  LegendaDoCanal: () => null,
  LegendaArrastavel: () => null,
}));
vi.mock('../AmostrasDeFonte', () => ({ AmostrasDeFonte: () => null }));
vi.mock('../PalcoDoCorte', () => ({ PalcoDoCorte: () => null }));
vi.mock('@/components/ui/imagem-ampliavel', () => ({ ImagemAmpliavel: () => null }));
// O robô do ChatGPT configurado: é assim que o elenco (e o campo do nome) aparece na capa.
vi.mock('@/features/capa-chatgpt/useCapaNoChatGPT', async (original) => ({
  ...(await original<typeof import('@/features/capa-chatgpt/useCapaNoChatGPT')>()),
  useConfiguracaoCapaChatgpt: () => ({ data: { projeto_url: 'https://chatgpt.com/g/p' } }),
  useElencoDaCapa: () => ({ data: [], isFetching: false, dataUpdatedAt: 0 }),
  useElencoEditado: () => [null, () => undefined],
  usePedidoDaCapa: () => ({ data: null }),
}));
vi.mock('@/features/channels/EstiloNoModal', () => ({ EstiloNoModal: () => null, FundosDoLimpo: () => null }));
vi.mock('@/features/channels/PalcoDoTipoNoModal', () => ({
  PalcoDoTipoNoModal: ({ rascunho, onMudar }: { rascunho: { nome: string }; onMudar: (r: { nome: string }) => void }) => (
    <input name="nome_do_palco" value={rascunho.nome} onChange={(e) => onMudar({ nome: e.target.value })} />
  ),
}));
vi.mock('@/features/channels/usePalcoDoModal', async () => {
  const react = await import('react');
  return {
    usePalcoDoModal: () => {
      const [rascunho, setRascunho] = react.useState({ nome: '' });
      const nada = () => undefined;
      return {
        rascunho,
        efetivo: {},
        componentes: null,
        estilo: 'atual',
        origem: 'canal',
        mudar: setRascunho,
        setEstilo: nada,
        paraPreset: nada,
        dePreset: nada,
        aplicar: nada,
        herdar: nada,
        salvando: false,
        mudou: rascunho.nome !== '',
      };
    },
  };
});

const short = {
  id: 's1',
  numero: 1,
  titulo: 'Trecho um',
  inicio_seg: 0,
  fim_seg: 30,
  duracao_seg: 30,
  gancho_tela: '',
  segmentos: [],
  ajustes_palco: {},
  recortes_palco: {},
  palco_preset: '',
  moldura: 'palco',
  arranjo_palco: '',
  fundo_editorial: '',
  legenda_cor: '',
  legenda_fonte: '',
} as unknown as ShortSugerido;
const video = { current: null };
const fonte = { largura: 1920, altura: 1080 };
const nada = () => undefined;

provarDescarte('post do short', {
  dialogo: (fechar) => <PostModal open onClose={fechar} short={short} />,
  semear: (qc) => qc.setQueryData(['shorts', 'post', 's1'], { gerado: true, titulo: 'Título', descricao: '', hashtags: [] }),
  mexer: (t) => t.digitar(campo(t, 'titulo'), 'Outro título'),
  valor: (t) => campo(t, 'titulo').props.value,
  mexido: 'Outro título',
});

provarDescarte('gancho da abertura', {
  dialogo: (fechar) => (
    <GanchoModal open onClose={fechar} short={short} plano={null} video={video} palavras={[]} ocupado={false} padrao={null} onGravar={nada} />
  ),
  mexer: (t) => t.digitar(campo(t, 'gancho_tela'), 'ninguém te conta isso'),
  valor: (t) => campo(t, 'gancho_tela').props.value,
  mexido: 'ninguém te conta isso',
});

provarDescarte('preset do gancho', {
  dialogo: (fechar) => (
    <PresetDoGanchoModal onClose={fechar} corteId="c1" presetId={null} amostra={undefined} plano={null} video={video} palavras={[]} />
  ),
  mexer: (t) => t.digitar(campo(t, 'nome'), 'amarelo com caixa'),
  valor: (t) => campo(t, 'nome').props.value,
  mexido: 'amarelo com caixa',
});

const presetDePalco = (fechar: () => void) => (
  <PresetDoPalcoModal onClose={fechar} corteId="c1" presetId={null} base={short} fonte={fonte} video={video} tempoAtualSeg={0} />
);
const semPresets = (qc: import('@tanstack/react-query').QueryClient) => {
  qc.setQueryData(['layout-presets', 'palco_short'], []);
  qc.setQueryData(['shorts', 'palco-padrao', 'c1'], { palco_padrao: '' });
};

provarDescarte('preset do palco (o nome)', {
  dialogo: presetDePalco,
  semear: semPresets,
  mexer: (t) => t.digitar(campo(t, 'nome'), 'rosto cheio'),
  valor: (t) => campo(t, 'nome').props.value,
  mexido: 'rosto cheio',
});

provarDescarte('preset do palco ("usar como padrão" desmarcado)', {
  dialogo: presetDePalco,
  semear: semPresets,
  mexer: (t) => marcar(t, 'virar_padrao', false),
  valor: (t) => campo(t, 'virar_padrao').props.checked,
  mexido: false,
});

provarDescarte('preset do palco (o palco do estilo)', {
  dialogo: presetDePalco,
  semear: semPresets,
  mexer: (t) => t.digitar(campo(t, 'nome_do_palco'), 'outro @'),
  valor: (t) => campo(t, 'nome_do_palco').props.value,
  mexido: 'outro @',
});

provarDescarte('definir o palco do short (o nome de um preset novo)', {
  dialogo: (fechar) => (
    <DefinirPalcoModal open onClose={fechar} short={short} corteId="c1" plano={null} fonte={fonte} video={video} ocupado={false} tempoAtualSeg={0} onAplicar={nada} />
  ),
  semear: (qc) => qc.setQueryData(['layout-presets', 'palco_short'], []),
  mexer: (t) => t.digitar(campo(t, 'nome'), 'live de terça'),
  valor: (t) => campo(t, 'nome').props.value,
  mexido: 'live de terça',
});

provarDescarte('definir o palco do short do canal', {
  dialogo: (fechar) => <DefinirPalcoDoCanalModal onClose={fechar} />,
  mexer: (t) => t.digitar(campo(t, 'nome_do_palco'), 'Canal'),
  valor: (t) => campo(t, 'nome_do_palco').props.value,
  mexido: 'Canal',
});

function Lote({ fechar }: { fechar: () => void }) {
  const [aberto] = useState(true);
  return <PublicarEmLoteModal open={aberto} onClose={fechar} corteId="c1" shorts={[]} publicacoes={[]} />;
}
const botaoDaRede = (t: Parameters<Parameters<typeof provarDescarte>[1]['mexer']>[0], rede: string) =>
  t.achar((n) => n.nodeName === 'BUTTON' && n.textContent.startsWith(rede))[0];

provarDescarte('publicar em lote (a rede marcada)', {
  dialogo: (fechar) => <Lote fechar={fechar} />,
  semear: (qc) => qc.setQueryData(['shorts', 'lote', 'atual'], { lote: null }),
  mexer: (t) => t.disparar(botaoDaRede(t, 'TikTok'), 'onClick'),
  valor: (t) => botaoDaRede(t, 'TikTok').props['aria-pressed'],
  mexido: true,
});

provarDescarte('capa do short (o nome da pessoa que vai na arte)', {
  dialogo: (fechar) => <CapaModal open onClose={fechar} short={short} />,
  semear: (qc) => qc.setQueryData(promptDaCapaKey('s1'), { prompt: 'uma capa' }),
  mexer: async (t) => {
    await t.disparar(t.botao('pessoa'), 'onClick');
    await t.digitar(campo(t, 'nome'), 'Fulana');
  },
  valor: (t) => campo(t, 'nome').props.value,
  mexido: 'Fulana',
});
