import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import type { ConferenciaDoBruto } from '../dizerCorrecao';
import { dizerParecer, type ParecerDaSincronia as Parecer } from '../dizerParecer';
import { ParecerDaSincronia } from '../ParecerDaSincronia';

// RN-56: todo bruto diz, no mesmo lugar, o que o app concluiu da sincronia dele.

type Medicao = NonNullable<Parecer['medicao']>;
const medicao = (muda: Partial<Medicao> = {}): Medicao => ({ situacao: 'no_tempo', sobra_ms: 0, interrompida: false, janelas_com_rosto: 20, janelas_medidas: 30, ...muda });
const parecer = (muda: Partial<Parecer> = {}): Parecer => ({
  base: 'sem_atraso', atraso_ms: 0, medicao: null, pode_medir: true, trecho_seg: 40, trecho_na_live_seg: 1040, curto_para_medir: false, falta_de_sinal: null, ...muda,
});
const TODAS = [
  'a_mao_pendente', 'corrigido', 'a_mao', 'montado', 'antigo', 'sem_a_correcao', 'sem_medida', 'sem_sinal', 'nao_mexeu', 'sem_atraso',
] as const satisfies readonly Parecer['base'][];

describe('o que o parecer diz sem medir o bruto', () => {
  it.each([
    ['a_mao_pendente', 0, 'Você mudou a sincronia à mão depois deste bruto. Regere o bruto para ela valer.', true, true],
    ['corrigido', 700, 'Corrigi a webcam em cerca de 0,7 s, mas não conferi se este bruto ficou no tempo.', false, false],
    ['a_mao', 0, 'Vale o seu acerto à mão neste bruto.', false, false],
    ['montado', 700, 'A webcam de uma passagem parece cerca de 0,7 s atrasada. Em vídeo montado, o app não corrige sozinho.', true, false],
    ['montado', 0, 'Vídeo montado: a webcam sai como veio da montagem, e o app não mede este bruto.', false, false],
    ['antigo', 0, 'Este bruto é de antes da correção automática, e não sei se está no tempo.', false, false],
    ['antigo', 700, 'Este bruto é de antes da correção automática, e na live a webcam parece cerca de 0,7 s atrasada. Regerar o bruto corrige.', true, true],
    ['sem_a_correcao', 700, 'Na live, a webcam parece cerca de 0,7 s atrasada, e este bruto saiu sem a correção. Regerar o bruto corrige.', true, true],
    ['nao_mexeu', 250, 'Na live, a webcam parece cerca de 0,3 s atrasada. É menos do que corrijo sozinho, e não mexi.', true, false],
    ['nao_mexeu', -700, 'Na live, a webcam parece cerca de 0,7 s adiantada. Não consegui corrigir este trecho.', true, false],
    ['sem_medida', 0, 'Não sei se este bruto está no tempo: a live não tem medida que valha.', false, false],
    ['sem_sinal', 0, 'Não sei se este bruto está no tempo: na live, não deu para comparar a boca com a voz.', false, false],
    ['sem_atraso', 0, 'A medida da live não achou atraso neste corte. O bruto em si não foi medido.', false, false],
  ] as const)('%s (%i ms)', (base, atraso_ms, texto, pedeDecisao, regerar) => {
    expect(dizerParecer(parecer({ base, atraso_ms }))).toMatchObject({ texto, pedeDecisao, regerar });
  });

  it('nunca dá o visto sem ter medido o próprio bruto', () => {
    for (const base of TODAS) expect(dizerParecer(parecer({ base })).tom).not.toBe('ok');
    expect(dizerParecer(parecer({ medicao: medicao() })).tom).toBe('ok');
  });
});

describe('a live em que não deu para comparar a boca com a voz', () => {
  type Falta = NonNullable<Parecer['falta_de_sinal']>;
  const falta = (muda: Partial<Falta> = {}) =>
    parecer({
      base: 'sem_sinal',
      falta_de_sinal: {
        motivo: 'pouco_rosto', janelas_com_rosto: 9, janelas_medidas: 160, webcam_da_live_mudou: false, corte_tem_outro_lugar: false, ...muda,
      },
    });

  it('pouco rosto: diz os números e pede para conferir o recorte', () => {
    expect(dizerParecer(falta())).toMatchObject({
      texto:
        'Não sei se este bruto está no tempo: na live, só achei rosto no lugar da webcam em 9 de 160 trechos medidos. ' +
        'Confira se o recorte da webcam, no padrão do Projeto, está sobre a câmera.',
      pedeDecisao: true, conferirLayout: true, regerar: false,
    });
    expect(dizerParecer(falta({ corte_tem_outro_lugar: true })).texto).toContain('Neste corte a webcam está em outro lugar');
  });

  it('o recorte já corrigido pede só regerar, que mede a live de novo', () => {
    const dito = dizerParecer(falta({ webcam_da_live_mudou: true }));
    expect(dito).toMatchObject({ regerar: true, pedeDecisao: true });
    expect(dito.texto).toContain('Regerar o bruto mede a live de novo.');
  });

  it('com rosto, não culpa o recorte nem promete a causa', () => {
    const dito = dizerParecer(falta({ motivo: 'sem_par', janelas_com_rosto: 120 }));
    expect(dito.texto).toContain('achei rosto em 120 de 160 trechos medidos, mas a boca não casou com a voz. Pode ser');
    expect(dito.conferirLayout).toBeFalsy();
    expect(dizerParecer(falta({ motivo: 'instavel' })).texto).toContain('não se sustentou');
    expect(dizerParecer(falta({ motivo: 'live_curta' })).texto).toContain('curta demais');
  });

  it('medido o bruto, a resposta dele toma o lugar da dúvida da live', () => {
    const dito = dizerParecer({ ...falta(), medicao: medicao({ situacao: 'nao_deu', janelas_com_rosto: 2 }) });
    expect(dito.texto).toBe('Não deu para medir este bruto: só achei rosto no lugar da webcam em 2 de 30 trechos medidos.');
  });
});

describe('o que o parecer diz depois de medir', () => {
  const dizer = (muda: Partial<Medicao>, base: Parecer['base'] = 'sem_atraso', atraso_ms = 0) =>
    dizerParecer(parecer({ base, atraso_ms, medicao: medicao(muda) }));

  it('no tempo, fora, medindo ou o motivo de não ter dado', () => {
    expect(dizer({}).texto).toBe('Medi este bruto, e a webcam está no tempo da voz.');
    expect(dizer({ situacao: 'conferindo' })).toMatchObject({ texto: 'Medindo este bruto…', tom: 'espera' });
    expect(dizer({ situacao: 'fora', sobra_ms: 300 })).toMatchObject({
      texto: 'Medi este bruto, e a webcam parece cerca de 0,3 s depois da voz.', pedeDecisao: true, regerar: false,
    });
    expect(dizer({ situacao: 'nao_deu' })).toMatchObject({
      texto: 'Não deu para medir este bruto: achei rosto em 20 de 30 trechos medidos, mas a boca não casou com a voz.', conferirLayout: false,
    });
    expect(dizer({ situacao: 'nao_deu', janelas_com_rosto: 2 })).toMatchObject({
      texto: 'Não deu para medir este bruto: só achei rosto no lugar da webcam em 2 de 30 trechos medidos.', conferirLayout: true,
    });
    expect(dizer({ situacao: 'nao_deu', interrompida: true }).texto).toBe('Não deu para medir este bruto: a medição não terminou.');
  });

  it('o acerto à mão e o que a live já dizia continuam à vista', () => {
    expect(dizer({}, 'a_mao').texto).toBe('Vale o seu acerto à mão. Medi este bruto, e a webcam está no tempo da voz.');
    expect(dizer({ situacao: 'fora', sobra_ms: -300 }, 'antigo', 700)).toMatchObject({
      texto: 'Medi este bruto, e a webcam parece cerca de 0,3 s antes da voz. Regerar o bruto corrige.', regerar: true,
    });
    const naoDeu = dizer({ situacao: 'nao_deu' }, 'sem_a_correcao', 700);
    expect(naoDeu.regerar).toBe(true);
    expect(naoDeu.texto).toContain('Regerar o bruto corrige. Não deu para medir este bruto');
  });

  it('o acerto à mão que ainda não está no bruto vence qualquer medição dele', () => {
    for (const situacao of ['no_tempo', 'fora', 'nao_deu', 'conferindo'] as const) {
      const dito = dizer({ situacao }, 'a_mao_pendente');
      expect(dito).toMatchObject({ regerar: true, pedeDecisao: true, tom: 'aviso' });
      expect(dito.texto).toContain('Você mudou a sincronia à mão depois deste bruto.');
    }
  });

  it('com a live sem sinal, regerar mede a live de novo, e não promete corrigir', () => {
    const falta_de_sinal = {
      motivo: 'pouco_rosto', janelas_com_rosto: 9, janelas_medidas: 160, webcam_da_live_mudou: true, corte_tem_outro_lugar: false,
    } as const;
    const com = (muda: Partial<Medicao>) => dizerParecer(parecer({ base: 'sem_sinal', falta_de_sinal, medicao: medicao(muda) }));
    expect(com({ situacao: 'fora', sobra_ms: 300 })).toMatchObject({
      texto: 'Medi este bruto, e a webcam parece cerca de 0,3 s depois da voz. Regerar o bruto mede a live de novo.', regerar: true,
    });
    expect(com({ situacao: 'nao_deu' }).regerar).toBe(true);
  });

  it('o corrigido que não guarda quanto não inventa zero', () => {
    for (const situacao of ['no_tempo', 'fora', 'nao_deu', 'conferindo'] as const) {
      expect(dizer({ situacao, sobra_ms: 300 }, 'corrigido', 0).texto).not.toContain('0,0');
    }
    expect(dizer({}, 'corrigido', 0).texto).toBe('Corrigi a webcam, e o bruto ficou no tempo.');
  });

  it('o que o app corrigiu usa as mesmas palavras do aviso em destaque', () => {
    expect(dizer({}, 'corrigido', 700).texto).toBe('Corrigi cerca de 0,7 s, e o bruto ficou no tempo.');
    expect(dizer({ situacao: 'fora', sobra_ms: 300 }, 'corrigido', 700).texto).toBe('Corrigi cerca de 0,7 s, mas ainda parece cerca de 0,3 s fora.');
  });
});

// Os cliques são provados no navegador: `backend/e2e/test_parecer_da_sincronia.py`.
describe('a linha na Pós', () => {
  const correcao: ConferenciaDoBruto = {
    situacao: 'no_tempo', aplicado_ms: 700, sobra_ms: 0, trecho_seg: 40, trecho_na_live_seg: 1040, visto: false, interrompida: false,
  };
  function desenhar(lido: Parecer | null, { cenas_validadas = 0, corrigido = null as ConferenciaDoBruto | null } = {}) {
    const client = new QueryClient();
    client.setQueryData(['correcao-do-bruto', 'c1', 'pronto'], corrigido);
    client.setQueryData(['parecer-da-sincronia', 'c1', 'pronto'], lido);
    return renderToStaticMarkup(
      <QueryClientProvider client={client}>
        <ToastProvider>
          <MemoryRouter>
          <ParecerDaSincronia
            projetoId="p1"
            corte={{ id: 'c1', cenas_validadas }}
            statusDoBruto="pronto"
            playerRef={{ current: null }}
            onRegerarBruto={() => {}}
          />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );
  }
  const discreta = (html: string) => html.includes('Conferir a sincronia') && html.includes('hidden=""');

  it('é discreta quando está bem, e as ações ficam a um clique', () => {
    const html = desenhar(parecer({ medicao: medicao(), pode_medir: false }));
    expect(discreta(html)).toBe(true);
    expect(html).toContain('Tocar um trecho com fala');
    expect(html).toContain('href="/projetos/p1/cortes/c1?fase=1&amp;ponto=1040&amp;pergunta=som"');
    expect(html).not.toContain('Medir');
    expect(html).not.toContain('Regerar bruto');
  });

  it('é destacada quando pede decisão, até o plano ser validado', () => {
    const pede = parecer({ base: 'sem_a_correcao', atraso_ms: 700 });
    const html = desenhar(pede);
    expect(discreta(html)).toBe(false);
    expect(html).toContain('Regerar bruto');
    expect(html).toContain('Medir este bruto');
    const validada = desenhar(pede, { cenas_validadas: 1 });
    expect(discreta(validada)).toBe(true);
    expect(validada).toContain('este bruto saiu sem a correção');
  });

  it('a correção que cumpriu o papel vira a linha discreta em vez de sumir', () => {
    const lido = parecer({ base: 'corrigido', atraso_ms: 700, medicao: medicao(), pode_medir: false });
    expect(desenhar(lido, { corrigido: correcao })).toContain('data-parte="correcao-do-bruto"');
    const depois = desenhar(lido, { corrigido: correcao, cenas_validadas: 1 });
    expect(depois).toContain('data-parte="parecer-da-sincronia"');
    expect(depois).toContain('Corrigi cerca de 0,7 s, e o bruto ficou no tempo.');
  });

  it('o acerto à mão pendente aparece no lugar do aviso da correção', () => {
    const html = desenhar(parecer({ base: 'a_mao_pendente', pode_medir: false, medicao: medicao() }), { corrigido: correcao });
    expect(html).toContain('Você mudou a sincronia à mão depois deste bruto.');
    expect(html).toContain('Regerar bruto');
    expect(html).not.toContain('data-parte="correcao-do-bruto"');
  });

  it('a conferência que parou no meio oferece medir de novo', () => {
    const html = desenhar(null, { corrigido: { ...correcao, situacao: 'nao_deu', interrompida: true } });
    expect(html).toContain('Medir de novo');
  });

  it('o bruto curto diz por que não oferece medir', () => {
    const html = desenhar(parecer({ pode_medir: false, curto_para_medir: true }));
    expect(html).toContain('Com menos de 3 minutos, não dá para medir este bruto.');
    expect(html).not.toContain('Medir este bruto');
  });

  it('sem bruto não há parecer', () => {
    expect(desenhar(null)).not.toContain('data-parte');
  });
});
