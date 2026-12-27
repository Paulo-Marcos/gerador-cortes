import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { QueryClient } from '@tanstack/react-query';
import { assentar, No } from '@/components/ui/__tests__/domDeElementos';
import { campo, clienteSemRede, fecharNoX, marcar, montarDialogo, perguntou, type Tela } from '@/components/ui/__tests__/provaDaGuarda';
import { corteKey } from '@/shared/chavesDeCache';
import { CAMPOS_DO_PALCO } from '../aplicarPalco';
import { transcricaoDoCorteKey } from '../legendasDoCorte';
import { perguntaDeApagar } from '../apagarPalco';
import { confirmarSemJanelaParaTodos } from '../palcoAcimaDoCorte';
import { palcoQueVale } from '../leiturasDosPadroes';
import { LinhaDeAjuste } from '../LinhaDeAjuste';
import { PadroesDoCorte } from '../PadroesDoCorte';
import { PresetsDoPalco } from '../PresetsDoPalco';
import { PresetDoPalcoModal } from '../PresetDoPalcoModal';
import type { PalcoPadrao, ShortSugerido } from '../shortsApi';
import { palcoLevadoKey } from '../trocarPadrao';
import { shortsDoCorteKey } from '../useShortsDoCorte';

// RN-81 na tela: de quem é o palco que vale, como definir o da live e o do canal, e a certeza
// de que herdar não grava nada no corte. A rede é de mentira e responde na hora.

interface Pedido { metodo: string; url: string; corpo: Record<string, unknown> }
const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  globalThis.requestAnimationFrame = () => 0;
  const estado = { pedidos: [] as { metodo: string; url: string; corpo: Record<string, unknown> }[], recusar: false, quemSegue: null as object | null };
  globalThis.fetch = (async (pedido: Request) => {
    const corpo = pedido.method === 'GET' ? {} : JSON.parse((await pedido.text()) || '{}');
    estado.pedidos.push({ metodo: pedido.method, url: pedido.url, corpo });
    if (estado.quemSegue && pedido.url.endsWith('/quem-segue')) return new Response(JSON.stringify(estado.quemSegue));
    const seguido = Boolean((estado.quemSegue as { cortes?: number } | null)?.cortes);
    if (seguido && pedido.url.endsWith('so_se_livre=true')) return new Response(JSON.stringify({ detail: 'em uso', codigo: 'palco_em_uso' }), { status: 400 });
    if (pedido.method === 'GET') return new Promise<Response>(() => {});
    return new Response(JSON.stringify(estado.recusar ? { detail: 'banco ocupado' } : { id: 'p1', ...corpo }), { status: estado.recusar ? 500 : 200 });
  }) as typeof fetch;
  return estado;
});
vi.mock('@radix-ui/react-dialog', () => import('@/components/ui/__tests__/radixDeMentira'));
vi.mock('@/components/ui/menu', () => {
  const caixa = ({ children }: { children: ReactNode }) => <div>{children}</div>;
  return {
    Menu: caixa, MenuContent: caixa, MenuRotulo: caixa, MenuTrigger: caixa,
    MenuItem: ({ children, onSelect }: { children: ReactNode; onSelect: () => void }) => <button data-preset onClick={onSelect}>{children}</button>,
  };
});
vi.mock('../PalcoPrevia', () => ({ PalcoPrevia: () => null }));
vi.mock('../EditorDePalco', () => ({ EditorDePalco: () => null, CamposDoPalco: () => null }));
vi.mock('../EditorDeRecorte', () => ({ EditorDeRecorte: () => null }));
vi.mock('../AmostrasDeFonte', () => ({ AmostrasDeFonte: () => null }));
vi.mock('../PalcoDoCorte', () => ({ PalcoDoCorte: () => null }));
vi.mock('../LegendaArrastavel', () => ({ LegendaArrastavel: () => null }));
vi.mock('@/features/channels/EstiloNoModal', () => ({ EstiloNoModal: () => null, FundosDoLimpo: () => null }));
vi.mock('@/features/channels/PalcoDoTipoNoModal', () => ({ PalcoDoTipoNoModal: () => null }));
vi.mock('@/features/channels/usePalcoDoModal', () => ({
  usePalcoDoModal: () => ({
    rascunho: {}, efetivo: {}, componentes: null, estilo: 'atual', origem: 'canal', salvando: false, mudou: false,
    mudar: () => undefined, setEstilo: () => undefined, paraPreset: () => ({ nome: { visivel: true } }),
    dePreset: () => undefined, aplicar: () => undefined, herdar: () => undefined,
  }),
}));
Object.assign(No.prototype, { getContext: () => null });

const PRESETS = [
  { id: 'p1', nome: 'Rosto cheio', tipo: 'palco_short', payload: { arranjo: 'cheia', recortes: { pessoa: {} }, legenda_cor: '#ff5a72', legenda_y: 60, palco: { nome: {} } } },
  { id: 'p2', nome: 'Dividida', tipo: 'palco_short', payload: { arranjo: 'dividida' } },
];
const NADA = { id: '', nome: '', origem: '' } as const;
const semPadrao: PalcoPadrao = {
  palco_padrao: '', nome: '', herda: NADA, da_live: '', do_canal: '', ajustes_do_corte: false, ajustes_a_mao: [], disponiveis: PRESETS, customizados: 0,
};
const daLive: PalcoPadrao = { ...semPadrao, nome: 'Rosto cheio', da_live: 'p1', herda: { id: 'p1', nome: 'Rosto cheio', origem: 'live' } };
const doCanal: PalcoPadrao = { ...semPadrao, nome: 'Dividida', do_canal: 'p2', herda: { id: 'p2', nome: 'Dividida', origem: 'canal' } };
const proprio: PalcoPadrao = { ...daLive, palco_padrao: 'p2', nome: 'Dividida' };
const intocado = {
  id: 's1', corte_id: 'c1', numero: 1, titulo: 'Trecho', inicio_seg: 0, fim_seg: 30, duracao_seg: 30, segmentos: [],
  palco_preset: '', palco_short_preset: '', moldura: 'palco',
  ...Object.fromEntries(CAMPOS_DO_PALCO.map((c) => [c.noTrecho, c.vazio])),
} as unknown as ShortSugerido;

let tela: Tela;
let qc: QueryClient;
const editarPalco = vi.fn();
const confirmar = vi.fn(() => true);
vi.stubGlobal('confirm', confirmar);

const cliente = (palco: PalcoPadrao) =>
  (qc = clienteSemRede((c) => {
    c.setQueryData(['shorts', 'palco-padrao', 'c1'], palco);
    c.setQueryData(['shorts', 'gancho-padrao', 'c1'], { gancho_padrao: '', nome: '', payload: {}, disponiveis: [], customizados: 0 });
    c.setQueryData(['shorts', 'gancho-padrao-do-canal'], '');
    c.setQueryData(['layout-presets', 'palco_short'], PRESETS);
    c.setQueryData(['shorts', 'palco', 'arranjos', 'c1'], { arranjos: [{ chave: 'cheia', nome: 'Tela cheia' }, { chave: 'dividida', nome: 'Dividida ao meio' }] });
    c.setQueryData(['shorts', 'palco', 'corte', 'c1'], { origem: 'corte', presets_disponiveis: [] });
    c.setQueryData(shortsDoCorteKey('c1'), { shorts: [intocado] });
    c.setQueryData(transcricaoDoCorteKey('c1'), { palavras: [] });
    c.setQueryData(corteKey('c1'), { id: 'c1', projeto_id: 'live1' });
  }));

async function abrirPadroes(palco: PalcoPadrao, shorts = [intocado]) {
  tela = await montarDialogo(
    <PadroesDoCorte corteId="c1" shorts={shorts} onIrAoTrecho={vi.fn()} onEditarPalco={editarPalco} onEditarGancho={vi.fn()} />,
    cliente(palco),
  );
}
const abrirDegraus = () => tela.disparar(tela.botao('definir para a live ou o canal'), 'onClick');
const rotulado = (nome: string) => tela.achar((n) => n.props['aria-label'] === nome)[0];
const opcaoVazia = () => tela.achar((n) => n.nodeName === 'OPTION' && n.props.value === '')[0].textContent;
const gravados = (): Pedido[] => h.pedidos.filter((p) => p.metodo !== 'GET' && !p.url.endsWith('/simular'));
const definirDe = (degrau: number) => tela.achar((n) => n.nodeName === 'BUTTON' && n.textContent.trim() === 'Definir')[degrau];

beforeEach(() => {
  h.pedidos.length = 0;
  h.recusar = false;
  h.quemSegue = null;
  editarPalco.mockReset();
  confirmar.mockReset().mockReturnValue(true);
});
afterEach(async () => {
  await tela?.limpar();
});

describe('a linha do palco diz o que vale e de quem é', () => {
  it('sem nenhum padrão definido, continua como era', async () => {
    await abrirPadroes(semPadrao);
    expect(opcaoVazia()).toBe('cada trecho decide');
    expect(tela.texto()).toContain('o app monta pelo que há no quadro');
    expect(rotulado('Editar o palco padrão').props.disabled).toBe(true);
  });

  it.each([
    ['live', daLive, 'padrão da live (Rosto cheio)', 'Tela cheia — janelas recortadas no palco · palco da live'],
    ['canal', doCanal, 'padrão do canal (Dividida)', 'Dividida ao meio — janelas marcadas no corte · palco do canal'],
  ])('herdando de %s, a opção vazia e a linha dizem de onde vem', async (_, palco, opcao, linha) => {
    await abrirPadroes(palco);
    expect(campo(tela, 'palco_padrao').props.value).toBe('');
    expect(opcaoVazia()).toBe(opcao);
    expect(tela.texto()).toContain(linha);
  });

  it('com escolha própria, vale a dela, e a opção vazia mostra o que se herdaria', async () => {
    await abrirPadroes(proprio);
    expect(campo(tela, 'palco_padrao').props.value).toBe('p2');
    expect(tela.texto()).toContain('Dividida ao meio — janelas marcadas no corte · escolhido neste corte');
    expect(opcaoVazia()).toBe('padrão da live (Rosto cheio)');
  });

  it('a legenda anda com o palco herdado, e o lápis dela abre esse palco', async () => {
    await abrirPadroes(daLive);
    expect(tela.texto()).toContain('vem do palco “Rosto cheio”, da live');
    await tela.disparar(rotulado('Editar a legenda padrão'), 'onClick');
    expect(editarPalco).toHaveBeenCalledWith('p1');
  });

  it('o trecho com palco próprio conta como fora do padrão herdado', async () => {
    await abrirPadroes({ ...daLive, customizados: 1 }, [{ ...intocado, arranjo_palco: 'dividida' } as ShortSugerido]);
    expect(tela.texto()).toContain('1 de 1 trecho foge do padrão');
    expect(tela.texto()).toContain('1 trecho não segue');
  });

  it('no trecho, o "seguir" diz de quem é o padrão', async () => {
    const nada = () => undefined;
    tela = await montarDialogo(
      <LinhaDeAjuste short={intocado} ocupado={false} onBorda={nada} onAcompanharRosto={nada} onEnquadrarPeloRosto={nada}
        enquadrando={false} vereditoDoRosto="" onPalco={nada} onSeguirPadrao={nada} palcoDoCorte={daLive} onDefinirPalco={nada} />,
      cliente(daLive),
    );
    expect(tela.texto()).toContain('padrão da live · Rosto cheio');
  });

  it('a escolha do corte vence a herança; sem nada, não há palco', () => {
    expect(palcoQueVale(proprio)).toEqual({ id: 'p2', nome: 'Dividida', origem: 'corte' });
    expect(palcoQueVale(daLive).origem).toBe('live');
    expect(palcoQueVale(undefined)).toEqual(NADA);
  });
});

describe('voltar a herdar', () => {
  it('grava só o vazio no corte: nenhum palco nem componente desce para ele', async () => {
    await abrirPadroes(proprio);
    await tela.digitar(campo(tela, 'palco_padrao'), '');
    await assentar();
    expect(gravados()).toHaveLength(1);
    expect(gravados()[0].url).toContain('/shorts/corte/c1/palco-padrao');
    expect(Object.values(gravados()[0].corpo)).toEqual(['']);
  });

  it('sem ajuste à mão, troca direto; com ajuste, diz o que sai e espera a resposta', async () => {
    await abrirPadroes(proprio);
    await tela.digitar(campo(tela, 'palco_padrao'), '');
    expect(confirmar).not.toHaveBeenCalled();
    await tela.limpar();
    h.pedidos.length = 0;

    confirmar.mockReturnValue(false);
    await abrirPadroes({ ...proprio, ajustes_a_mao: ['nome', 'contorno'] });
    await tela.digitar(campo(tela, 'palco_padrao'), '');
    await assentar();
    expect(confirmar).toHaveBeenCalledWith(
      'Este corte tem ajustes feitos à mão no palco: nome, contorno. Eles saem, e passa a valer o palco da live (Rosto cheio). Continuar?',
    );
    expect(gravados()).toHaveLength(0);
    expect(campo(tela, 'palco_padrao').props.value).toBe('p2');

    confirmar.mockReturnValue(true);
    await tela.digitar(campo(tela, 'palco_padrao'), '');
    await assentar();
    expect(gravados()).toHaveLength(1);
  });

  it('o nome, o @ e o contorno são relidos: os do preset antigo saíram', async () => {
    await abrirPadroes(proprio);
    const componentes = ['palco-do-escopo', 'canal', 'short', 'live1', 'c1'];
    qc.setQueryData(componentes, { origem: 'corte' });
    await tela.digitar(campo(tela, 'palco_padrao'), '');
    await assentar();
    expect(qc.getQueryState(componentes)?.isInvalidated).toBe(true);
  });

  it('espera o palco que ainda está a caminho do corte: chegaria depois e ficaria preso', async () => {
    await abrirPadroes(proprio);
    const levando = qc.getMutationCache().build(qc, { mutationKey: palcoLevadoKey('c1'), mutationFn: () => new Promise(() => {}) });
    void levando.execute(undefined);
    await assentar();
    expect(campo(tela, 'palco_padrao').props.disabled).toBe(true);
  });
});

describe('o palco da live e o do canal', () => {
  it('avisa que vale para os outros cortes, e marca o que está em uso', async () => {
    await abrirPadroes(daLive);
    await abrirDegraus();
    expect(tela.texto()).toContain('vale também para os outros cortes que não escolheram');
    expect(rotulado('Palco da live').textContent).toContain('em uso');
    expect(rotulado('Palco do canal').textContent).toContain('não definido');
  });

  it.each([
    [0, 'padrao-da-live/live1'],
    [1, 'padrao-do-canal'],
  ])('"Definir" usa o palco que vale no corte (degrau %i)', async (degrau, endereco) => {
    await abrirPadroes({ ...proprio, palco_padrao: 'p1', da_live: 'p2' });
    await abrirDegraus();
    await tela.disparar(definirDe(degrau), 'onClick');
    await assentar();
    expect(gravados()).toHaveLength(1);
    expect(gravados()[0].url).toContain(endereco);
    expect(gravados()[0].corpo).toEqual({ preset_id: 'p1' });
    expect(confirmar).not.toHaveBeenCalled();
  });

  it('escolher na seta define aquele preset, e os cortes que herdam são relidos', async () => {
    await abrirPadroes(semPadrao);
    qc.setQueryData(['shorts', 'palco-padrao', 'outro'], semPadrao);
    await abrirDegraus();
    expect(definirDe(0).props.disabled).toBe(true);
    const naLive = tela.achar((n) => 'data-preset' in n.props && n.textContent === 'Rosto cheio')[0];
    await tela.disparar(naLive, 'onClick');
    await assentar();
    expect(gravados()[0].corpo).toEqual({ preset_id: 'p1' });
    expect(qc.getQueryState(['shorts', 'palco-padrao', 'outro'])?.isInvalidated).toBe(true);
  });

  it.each([
    ['Tirar o palco da live', 'padrao-da-live/live1'],
    ['Tirar o palco do canal', 'padrao-do-canal'],
  ])('%s', async (botao, endereco) => {
    await abrirPadroes({ ...daLive, do_canal: 'p2' });
    await abrirDegraus();
    await tela.disparar(rotulado(botao), 'onClick');
    await assentar();
    expect(gravados()[0].url).toContain(endereco);
    expect(gravados()[0].corpo).toEqual({ preset_id: '' });
  });

  it('preset sem janela marcada só vira padrão depois do aviso', async () => {
    await abrirPadroes(proprio);
    await abrirDegraus();
    confirmar.mockReturnValue(false);
    await tela.disparar(definirDe(1), 'onClick');
    expect(confirmar).toHaveBeenCalledWith(expect.stringContaining('“Dividida” não tem janela marcada'));
    expect(gravados()).toHaveLength(0);
    confirmar.mockReturnValue(true);
    await tela.disparar(definirDe(1), 'onClick');
    await assentar();
    expect(gravados()).toHaveLength(1);
  });

  it('a gravação que falha diz por quê', async () => {
    h.recusar = true;
    await abrirPadroes({ ...daLive, do_canal: 'p2' });
    await abrirDegraus();
    await tela.disparar(rotulado('Tirar o palco do canal'), 'onClick');
    await assentar();
    expect(tela.texto()).toContain('Não salvou: banco ocupado');
  });
});

describe('o corte que herda, mas tem nome, @ ou contorno próprios', () => {
  it('avisa, e "usar os do palco" os tira do corte', async () => {
    await abrirPadroes({ ...daLive, ajustes_do_corte: true });
    expect(tela.texto()).toContain('contorno próprios por cima deste palco');
    await tela.disparar(tela.botao('usar os do palco'), 'onClick');
    await assentar();
    expect(gravados()[0].corpo).toMatchObject({ escopo: 'corte', tipo: 'short', corte_id: 'c1', componentes: null });
  });

  it('com palco escolhido no corte, eles são dele: não há aviso', async () => {
    await abrirPadroes({ ...proprio, ajustes_do_corte: true });
    expect(tela.texto()).not.toContain('por cima deste palco');
  });
});

describe('o lápis num palco herdado edita o preset de todos', () => {
  const fechou = vi.fn();
  const abrirEditor = async (palco: PalcoPadrao, presetId: string | null) => {
    fechou.mockReset();
    tela = await montarDialogo(
      <PresetDoPalcoModal onClose={fechou} corteId="c1" presetId={presetId} base={intocado}
        fonte={{ largura: 1920, altura: 1080 }} video={{ current: null }} tempoAtualSeg={0} />,
      cliente(palco),
    );
  };

  it('avisa, e salvar não escolhe o palco no corte nem leva nada a ele', async () => {
    await abrirEditor(daLive, 'p1');
    expect(tela.texto()).toContain('Este é o palco da live: salvar ou apagar muda todos os cortes que o herdam');
    expect(campo(tela, 'virar_padrao').props.checked).toBe(false);
    await tela.disparar(tela.botao('Salvar alterações'), 'onClick');
    await assentar();
    expect(gravados().map((p) => p.url).filter((url) => !url.includes('/presets/layout'))).toEqual([]);
    expect(fechou).toHaveBeenCalledOnce();
  });

  it('marcar "usar neste corte" é alteração', async () => {
    await abrirEditor(daLive, 'p1');
    await marcar(tela, 'virar_padrao', true);
    await fecharNoX(tela);
    expect(perguntou(tela)).toBe(true);
  });

  it('intocado fecha direto', async () => {
    await abrirEditor(daLive, 'p1');
    await fecharNoX(tela);
    expect(fechou).toHaveBeenCalledOnce();
  });

  it('apagar diz quem segue o preset, e só apaga com a resposta', async () => {
    h.quemSegue = { cortes: 2, cortes_com_ajustes: 1, lives: 1, canal: true };
    await abrirEditor(daLive, 'p1');
    confirmar.mockReturnValue(false);
    await tela.disparar(tela.botao('apagar'), 'onClick');
    await assentar();
    expect(confirmar).toHaveBeenCalledOnce();
    expect(confirmar).toHaveBeenCalledWith(expect.stringContaining('2 cortes, 1 live e o canal'));
    expect(gravados()).toHaveLength(0);

    confirmar.mockReturnValue(true);
    await tela.disparar(tela.botao('apagar'), 'onClick');
    await assentar();
    expect(gravados().map((p) => p.metodo)).toEqual(['DELETE']);
    expect(fechou).toHaveBeenCalledOnce();
  });

  it('sem a lista de presets lida, definir para todos também pergunta', () => {
    confirmar.mockReturnValue(false);
    expect(confirmarSemJanelaParaTodos(undefined, 'live')).toBe(false);
    expect(confirmar).toHaveBeenCalledWith(expect.stringContaining('Não consegui conferir'));
  });

  it('na lista de presets, só pergunta pelo que alguém segue', async () => {
    const abrirLista = async (cortes: number) => {
      h.quemSegue = { cortes, cortes_com_ajustes: 0, lives: 0, canal: false };
      tela = await montarDialogo(<PresetsDoPalco comoEstaHoje={() => ({}) as never} onAplicar={() => undefined} ocupado={false} />, cliente(daLive));
      await assentar();
      await tela.disparar(rotulado('Apagar Rosto cheio'), 'onClick');
      await assentar();
    };
    confirmar.mockReturnValue(false);
    await abrirLista(3);
    expect(confirmar).toHaveBeenCalledWith(expect.stringContaining('3 cortes'));
    expect(gravados().every((p) => p.url.endsWith('so_se_livre=true'))).toBe(true);
    h.pedidos.length = 0;
    await tela.limpar();
    confirmar.mockClear();
    await abrirLista(0);
    expect(confirmar).not.toHaveBeenCalled();
    expect(gravados().map((p) => p.metodo)).toEqual(['DELETE']);
  });

  it('a pergunta de apagar: ninguém usa, ajustes que saem junto, e quando não deu para conferir', () => {
    const ninguem = { cortes: 0, cortes_com_ajustes: 0, lives: 0, canal: false };
    expect(perguntaDeApagar('X', ninguem)).toBe('Apagar o preset de palco "X"?');
    expect(perguntaDeApagar('X', { ...ninguem, cortes: 1, cortes_com_ajustes: 1 })).toContain('1 corte tem ajustes feitos à mão no palco, que saem junto');
    expect(perguntaDeApagar('X', null)).toContain('Não consegui conferir');
  });

  it('o palco do corte que também é o do canal avisa igual', async () => {
    await abrirEditor({ ...proprio, do_canal: 'p2' }, 'p2');
    expect(tela.texto()).toContain('Este é o palco do canal');
    expect(campo(tela, 'virar_padrao').props.checked).toBe(true);
  });

  it('o palco só deste corte não avisa, e o novo parte do herdado', async () => {
    await abrirEditor(proprio, 'p2');
    expect(tela.texto()).not.toContain('muda todos os cortes');
    await tela.limpar();
    await abrirEditor(daLive, null);
    expect(tela.texto()).toContain('partindo de "Rosto cheio"');
  });
});
