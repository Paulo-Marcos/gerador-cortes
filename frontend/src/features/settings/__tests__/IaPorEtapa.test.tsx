import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { TooltipProvider } from '@/components/ui/tooltip';
import { useIaDaEtapa } from '@/lib/iaPorEtapa';
import type { IaDaEtapa } from '../api';
import { IaPorEtapa } from '../IaPorEtapa';
import { CHAVE_IAS_POR_ETAPA, mapaDasIas, porGrupo, todasCom } from '../iasPorEtapa';
import { ProvedorDasIas } from '../ProvedorDasIas';

// RN-89: a tela da escolha e o que ela leva aos botões das outras telas.

const etapa = (parcial: Partial<IaDaEtapa>): IaDaEtapa => ({
  key: 'cenas',
  grupo: 'Corte',
  rotulo: 'Cenas',
  descricao: 'Cria os cards.',
  valor: 'claude',
  padrao: 'claude',
  opcoes: ['claude', 'gemini'],
  ia_do_clique: 'claude',
  ...parcial,
});

const ETAPAS = [
  etapa({ key: 'analise', grupo: 'Live', rotulo: 'Análise da live', valor: 'as_duas', padrao: 'as_duas', opcoes: ['as_duas', 'claude', 'gemini'] }),
  etapa({ valor: 'gemini', ia_do_clique: 'gemini' }),
  etapa({ key: 'metadados', rotulo: 'Metadados e capítulos' }),
];

function renderCom(filho: React.ReactNode) {
  const qc = new QueryClient();
  qc.setQueryData(CHAVE_IAS_POR_ETAPA, { etapas: ETAPAS });
  return renderToStaticMarkup(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <TooltipProvider>{filho}</TooltipProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe('a tela da IA por etapa', () => {
  const html = renderCom(<IaPorEtapa />);
  const trecho = (rotulo: string) =>
    html.slice(html.indexOf(`aria-label="IA da etapa ${rotulo}"`)).split('</li>')[0];

  it('mostra cada etapa com a escolhida marcada', () => {
    expect(trecho('Cenas')).toMatch(/data-state="on"[^>]*>.*?Gemini/);
    expect(trecho('Metadados e capítulos')).toMatch(/data-state="on"[^>]*>.*?Claude/);
  });

  it('só a etapa que aceita as duas as oferece', () => {
    expect(trecho('Análise da live')).toContain('As duas');
    expect(trecho('Cenas')).not.toContain('As duas');
  });

  it('diz o de fábrica só na etapa que mudou', () => {
    expect(html.match(/De fábrica:/g)).toHaveLength(1);
  });

  it('oferece mudar todas e explica o que não tem escolha', () => {
    expect(html).toContain('Tudo no Claude');
    expect(html).toContain('Tudo no Gemini');
    expect(html).toContain('Voltar ao de fábrica');
    expect(html).toContain('só a API do Gemini desenha');
    expect(html).toContain('Ajuste de uma cena só');
  });
});

describe('as contas da tela', () => {
  it('junta por grupo na ordem que veio', () => {
    expect(porGrupo(ETAPAS).map((g) => [g.grupo, g.etapas.length])).toEqual([
      ['Live', 1],
      ['Corte', 2],
    ]);
  });

  it('mudar todas manda uma escolha por etapa, e vazio volta ao de fábrica', () => {
    expect(todasCom(ETAPAS, 'gemini')).toEqual({ analise: 'gemini', cenas: 'gemini', metadados: 'gemini' });
    expect(todasCom(ETAPAS, '')).toEqual({ analise: '', cenas: '', metadados: '' });
  });

  it('o mapa leva o valor e quem atende o clique', () => {
    expect(mapaDasIas(ETAPAS).analise).toEqual({ valor: 'as_duas', ia: 'claude' });
  });
});

describe('ProvedorDasIas', () => {
  const Mostra = () => <i>{useIaDaEtapa('cenas')}</i>;

  it('entrega às telas a IA escolhida', () => {
    expect(renderCom(<ProvedorDasIas><Mostra /></ProvedorDasIas>)).toContain('<i>gemini</i>');
  });

  it('sem a configuração, vale a de fábrica', () => {
    expect(renderCom(<Mostra />)).toContain('<i>claude</i>');
  });
});
