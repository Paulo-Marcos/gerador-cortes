import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { esperarPrimarios } from '@/shared/qualidade/__tests__/primariosDaTela';
import { analisesApi, type ErroDoRobo, type ErrosDoRobo, type SemanaDeErros } from '../api';
import { AnalisesPage } from '../AnalisesPage';
import { ErrosDoRoboNaPublicacao } from '../ErrosDoRoboNaPublicacao';
import { CATEGORIAS, resumirSemana } from '../errosDoRobo';
import { useErrosDoRobo } from '../useErrosDoRobo';

// RN-55: a contagem dos erros do robô por semana, na tela de Análises.

// O cliente gerado lê o endereço ao ser importado, e o `Request` do Node recusa URL relativa.
const h = vi.hoisted(() => {
  vi.stubEnv('VITE_API_URL', 'http://api.test/api');
  return { consulta: null as null | object };
});
vi.mock('../useErrosDoRobo', async (original) => {
  const real = await original<typeof import('../useErrosDoRobo')>();
  return { useErrosDoRobo: () => h.consulta ?? real.useErrosDoRobo() };
});
vi.mock('@/upgrade/UpgradeChrome', () => ({ useDefinirChrome: () => undefined }));

const semana = (extra: Partial<SemanaDeErros> = {}, contagem = {}): SemanaDeErros => ({
  inicio: '2026-12-21',
  fim: '2026-12-27',
  por_categoria: { pagina_mudou: 0, navegador: 0, login: 0, api: 0, outro: 0, sem_categoria: 0, ...contagem },
  total: 0,
  resolvidos_sozinhos: 0,
  ...extra,
});
const erro = (extra: Partial<ErroDoRobo> = {}): ErroDoRobo => ({
  ocorrido_em: '2026-12-22T09:05',
  alvo_id: 's1',
  plataforma_rotulo: 'TikTok',
  rotulo: 'O corte da semana',
  categoria: 'pagina_mudou',
  mensagem: 'Timeout 5000ms no campo da legenda',
  resolvido_sozinho: false,
  ...extra,
});
const COM_ERRO: ErrosDoRobo = {
  semanas: [
    semana({ total: 4, resolvidos_sozinhos: 5 }, { pagina_mudou: 3, api: 1 }),
    semana({ inicio: '2026-12-14', fim: '2026-12-20' }),
  ],
  recentes: [erro()],
};

const cliente = () => new QueryClient({ defaultOptions: { queries: { retry: false } } });
function montar(dados: ErrosDoRobo | undefined, no = <ErrosDoRoboNaPublicacao />, qc = cliente()) {
  if (dados) qc.setQueryData(['analises', 'erros-do-robo'], dados);
  return renderToStaticMarkup(
    <MemoryRouter>
      <QueryClientProvider client={qc}>{no}</QueryClientProvider>
    </MemoryRouter>,
  );
}
/** Só o que está entre as tags: colher o texto, e não apagar a tag, nunca deixa sobrar um `<`. */
const textoDe = (html: string) => [...`>${html}`.matchAll(/>([^<>]+)/g)].map(([, texto]) => texto).join('');
/** O texto de cada linha da tabela, célula a célula. */
const linhas = (html: string) =>
  [...html.matchAll(/<tr[^>]*>(.*?)<\/tr>/g)].map(([, tr]) =>
    [...tr.matchAll(/<t[hd][^>]*>(.*?)<\/t[hd]>/g)].map(([, celula]) => textoDe(celula)),
  );

afterEach(() => {
  h.consulta = null;
  vi.unstubAllGlobals();
});

describe('os erros do robô em Análises', () => {
  it('a página de Análises mostra o quadro, sem botão primário', () => {
    const html = montar(COM_ERRO, <AnalisesPage />);
    expect(html).toContain('Erros do robô de publicação');
    esperarPrimarios(html, 'Analises');
  });

  it('o quadro pede a contagem à rota do backend', async () => {
    const buscar = vi.fn(async (pedido: Request) => {
      void pedido;
      return new Response(JSON.stringify(COM_ERRO), { headers: { 'Content-Type': 'application/json' } });
    });
    vi.stubGlobal('fetch', buscar);
    const qc = cliente();
    let consulta: ReturnType<typeof useErrosDoRobo> | undefined;
    const Espia = () => {
      consulta = useErrosDoRobo();
      return null;
    };
    montar(undefined, <Espia />, qc);

    await consulta?.refetch();

    expect(new URL(buscar.mock.calls[0][0].url).pathname).toBe('/api/shorts/lote/erros');
    expect(qc.getQueryData(['analises', 'erros-do-robo'])).toEqual(COM_ERRO);
    expect(await analisesApi.errosDoRobo()).toEqual(COM_ERRO);
  });

  it('o resumo da semana se lê sem abrir o quadro', () => {
    const html = montar(COM_ERRO);
    const resumo = html.match(/<summary[^>]*>(.*?)<\/summary>/)?.[1] ?? '';
    expect(textoDe(resumo)).toBe('Erros do robô de publicação · Nesta semana: 4 erros · página mudou 3 · API 1');
    expect(html).not.toMatch(/<details[^>]* open/);
  });

  it('a semana sem erro diz isso, e um erro só vai no singular', () => {
    expect(resumirSemana(semana())).toBe('Nesta semana: nenhum erro');
    expect(resumirSemana(semana({ total: 1 }, { login: 1 }))).toBe('Nesta semana: 1 erro · login 1');
  });

  it('a tabela traz cada categoria por semana, o total e os resolvidos à parte', () => {
    expect(linhas(montar(COM_ERRO)).slice(0, 3)).toEqual([
      ['Semana', 'Página mudou', 'Navegador', 'Login', 'API', 'Outro', 'Total', 'Resolvidos sozinhos'],
      ['21/12 a 27/12', '3', '0', '0', '1', '0', '4', '5'],
      ['14/12 a 20/12', '0', '0', '0', '0', '0', '0', '0'],
    ]);
  });

  it('"Sem categoria" vira coluna enquanto houver erro antigo na janela', () => {
    const antigo = { ...COM_ERRO, semanas: [semana(), semana({ total: 2 }, { sem_categoria: 2 })] };
    const [titulos, , passada] = linhas(montar(antigo));
    expect(passada[titulos.indexOf('Sem categoria')]).toBe('2');
  });

  it('cada erro recente traz quando, a rede, o vídeo, a categoria e a mensagem original', () => {
    expect(linhas(montar(COM_ERRO)).at(-1)).toEqual([
      '22/12 09:05',
      'TikTok',
      'Página mudou',
      'O corte da semana' + 'Timeout 5000ms no campo da legenda',
    ]);
  });

  it.each(Object.entries(CATEGORIAS))('a categoria %s aparece com o nome dela', (categoria, { nome }) => {
    const recentes = [erro({ categoria: categoria as ErroDoRobo['categoria'] })];
    expect(linhas(montar({ ...COM_ERRO, recentes })).at(-1)?.[2]).toBe(nome);
  });

  it('o que se resolveu sozinho não parece erro', () => {
    const recentes = [erro({ categoria: 'navegador', resolvido_sozinho: true })];
    const html = montar({ ...COM_ERRO, recentes });
    expect(linhas(html).at(-1)?.[2]).toBe('Resolvido sozinho');
    expect(html).toContain('data-tom="ok"');
    expect(html).not.toContain('data-tom="erro"');
  });

  it('vídeo apagado e mensagem vazia não deixam a célula em branco', () => {
    const recentes = [erro({ rotulo: '', mensagem: '' })];
    expect(linhas(montar({ ...COM_ERRO, recentes })).at(-1)?.[3]).toBe('Vídeo apagado do appSem mensagem gravada.');
  });

  it('sem erro nenhum, uma linha diz isso no lugar das tabelas', () => {
    const html = montar({ semanas: [semana(), semana()], recentes: [] });
    expect(html).toContain('Nenhum nas últimas 2 semanas');
    expect(html).not.toContain('<table');
  });

  it('buscando, avisa; com o backend fora, diz que falhou em vez de "nenhum erro"', () => {
    expect(montar(undefined)).toContain('Buscando os erros do robô…');

    h.consulta = { data: undefined, isError: true, error: new Error('caiu'), refetch: vi.fn() };
    const html = montar(undefined);
    expect(html).toContain('Não consegui carregar os erros do robô');
    expect(html).not.toContain('Nenhum nas últimas');
  });
});
