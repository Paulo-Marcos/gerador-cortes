import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { ToastProvider } from '@/components/ui/toaster';
import { ScreenHeader } from '@/upgrade/ScreenHeader';
import { ConteudoDaBiblioteca, type EstadoDaBiblioteca } from '../BibliotecaPage';
import { saudacao } from '../regrasDaBiblioteca';
import { consultaDoOperador, useNomeDoOperador } from '../useSalaDaBiblioteca';
import { projeto } from './fixtures/projetoDaSala';

// D-1148 (E-069 H-15; DIRECAO §5, §7.1, §7.12 e §8.2): a Biblioteca nos quatro estados.
// D-1282: cheia, ela é a grade de todas as lives — a sala de entrada saiu.
//
// A primária se prova contando `data-variant="primario"`, que é o que o Button grava. A catraca `umPrimarioPorTela` conta `"primary"` e está quebrada (D-1138);
// quando ela for corrigida, esta tela passa a chamar `esperarPrimarios` também.

const contarPrimarios = (html: string) => (html.match(/data-variant="primario"/g) ?? []).length;

function montar(estado: EstadoDaBiblioteca) {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter>
          <ConteudoDaBiblioteca estado={estado} />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

const nada = () => undefined;
const CASA = [
  projeto({ id: 'destaque', titulo_live: 'A live do destaque', data_live: '20261120', total_cortes: 6 }),
  projeto({ id: 'espera', titulo_live: 'Outra live', data_live: '20261118', total_cortes: 2, total_aprovados: 1 }),
  projeto({ id: 'noar', titulo_live: 'A que subiu', data_live: '20261116', total_cortes: 1, total_publicados: 1 }),
];

const CHEIO: EstadoDaBiblioteca = { tipo: 'cheio', projetos: CASA };
const VAZIO: EstadoDaBiblioteca = { tipo: 'vazio', onBuscarLives: nada, onLigarCanal: nada };

describe('Biblioteca cheia: a grade de todas as lives (§7.1, D-1282)', () => {
  const html = montar(CHEIO);

  it('abre direto na grade, com a busca e os chips, sem a sala nem o "Voltar à sala"', () => {
    expect(html).toContain('aria-label="Todas as lives"');
    expect(html).toContain('Buscar pelo título da live');
    expect(html).toMatch(/aria-pressed="(true|false)"[^>]*>(<[^>]*>)*Não publicados/);
    expect(html).not.toContain('Voltar à sala');
    expect(html).not.toContain('Continue de onde parou');
    expect(html).not.toContain('Esperando você');
  });

  it('um cartão por live, sem primária (é tela de escolha)', () => {
    expect((html.match(/role="article"/g) ?? []).length).toBe(CASA.length);
    expect(contarPrimarios(html)).toBe(0);
  });

  it('cada cartão tem um selo e uma ação de texto; o resto mora no ⋯', () => {
    const inicio = html.indexOf('aria-label="Outra live"');
    const cartao = html.slice(inicio, html.indexOf('role="article"', inicio + 1));
    expect((cartao.match(/data-tom="/g) ?? []).length).toBe(1);
    expect((cartao.match(/data-variant="link-de-acao"/g) ?? []).length).toBe(1);
    expect(cartao).toContain('Mais ações da live Outra live');
    expect(cartao).not.toContain('Remover projeto');
  });
});

describe('Biblioteca vazia, canal novo (§7.12)', () => {
  const html = montar(VAZIO);

  it('"Cole o link" com "Baixar a live" como a única primária', () => {
    expect(html).toContain('Cole o link de uma live do YouTube');
    expect(contarPrimarios(html)).toBe(1);
    expect(html).toMatch(/data-variant="primario"[^>]*>(<[^>]*>)*Baixar a live/);
    expect(html).toContain('Ou buscar as lives do canal-fonte');
  });

  it('o caminho em três passos e o lembrete do canal de destino', () => {
    expect(html).toContain('Ela baixa e transcreve');
    expect(html).toContain('A IA propõe os cortes');
    expect(html).toContain('Você aprova e publica');
    expect(html).toContain('ligue o canal de destino');
    expect(montar({ ...VAZIO, destino: '@sapo' } as EstadoDaBiblioteca)).toContain('Os cortes vão ao ar em @sapo.');
  });
});

describe('carregando e erro (§3.4)', () => {
  it('carregando diz o que busca, em role="status"', () => {
    const html = montar({ tipo: 'carregando' });
    expect(html).toContain('role="status"');
    expect(html).toContain('Buscando as lives…');
    expect(contarPrimarios(html)).toBe(0);
  });

  it('erro diz o motivo e oferece tentar de novo, em role="alert"', () => {
    const html = montar({ tipo: 'erro', motivo: 'O backend não respondeu.', tentar: nada });
    expect(html).toContain('role="alert"');
    expect(html).toContain('Não deu para carregar as lives');
    expect(html).toContain('O backend não respondeu.');
    expect(html).toContain('Tentar de novo');
  });
});

describe('a saudação usa o nome do operador (GET /api/operador, D-1129)', () => {
  function Saudacao() {
    return <>{saudacao(21, useNomeDoOperador())}</>;
  }
  const comNome = (nome?: string) => {
    const qc = new QueryClient();
    if (nome !== undefined) qc.setQueryData(consultaDoOperador.queryKey, { nome });
    return renderToStaticMarkup(
      <QueryClientProvider client={qc}>
        <Saudacao />
      </QueryClientProvider>,
    );
  };

  it('com nome, "Boa noite, Paulo."; sem nome (ou sem resposta), "Boa noite."', () => {
    expect(comNome('Paulo Marcos')).toBe('Boa noite, Paulo.');
    expect(comNome('')).toBe('Boa noite.');
    expect(comNome()).toBe('Boa noite.');
  });

  it('o nome vai no feixe do h1, pelo ScreenHeader', () => {
    const h1 = renderToStaticMarkup(<ScreenHeader titulo={saudacao(21, 'Paulo')} />);
    expect(h1).toMatch(/<h1[^>]*>Boa noite, <span class="[^"]*text-feixe[^"]*">Paulo\.<\/span><\/h1>/);
  });
});

describe('a roupa da Biblioteca (§8.2)', () => {
  const telas = [montar(CHEIO), montar(VAZIO), montar({ tipo: 'carregando' })];
  const FONTES = [
    'BibliotecaPage', 'CartaoComFio', 'CanalNovo', 'ListaCompleta',
    'ProjetoCardAp', 'CapaDoProjetoCard', 'NovoProjetoForm', 'RedesDoProjeto',
  ].map((n) => readFileSync(resolve(__dirname, '..', `${n}.tsx`), 'utf8'));

  it('nenhum style de aparência: só a geometria por variável CSS (--p, --inicio)', () => {
    // A grade fica de fora do HTML: o Select do Radix escreve o próprio `style` (o
    // `<select>` escondido para o leitor de tela). O `<svg>` do Icon compartilhado leva
    // `flex-shrink:0`. Nenhum dos dois é desta tela; a fonte dela está coberta logo abaixo.
    for (const html of [telas[1], telas[2]]) {
      for (const [, estilo] of html.matchAll(/<(?!svg)[a-z]+[^>]* style="([^"]*)"/g)) {
        expect(estilo.split(';').filter((d) => d && !d.trim().startsWith('--'))).toEqual([]);
      }
    }
    for (const fonte of FONTES) expect(fonte).not.toMatch(/style=\{\{/);
  });

  it('a escala de fonte, sem px à mão, sem tokens antigos nem o .btn legado', () => {
    for (const fonte of FONTES) {
      expect(fonte).not.toMatch(/text-\[\d+(\.\d+)?px\]|fontSize/);
      expect(fonte).not.toMatch(/var\(--(wb-|mute|dim|line|panel|inset|r\d)/);
      expect(fonte).not.toMatch(/className="btn|'btn /);
    }
  });

  it('todo botão da tela tem foco de verdade', () => {
    // O gatilho do Select (role="combobox") é do kit e tem o anel de foco dele (ring-foco).
    for (const html of [telas[0], telas[1]]) {
      const proprios = [...html.matchAll(/<button[^>]*>/g)]
        .map((m) => m[0])
        .filter((b) => !b.includes('aria-haspopup') && !b.includes('role="combobox"'));
      expect(proprios.length).toBeGreaterThan(0);
      for (const b of proprios) {
        expect(b).toMatch(/focus-visible:outline-foco/);
      }
    }
  });

  it('sem backdrop-filter; o feixe só no primário (o do h1 é o ScreenHeader)', () => {
    for (const html of telas) {
      expect(html).not.toMatch(/backdrop/);
      expect(html).not.toContain('text-feixe');
      // O mapa só acende o corte ABERTO (`aria-[current=true]:bg-feixe`); aqui nenhum está.
      const comFeixe = [...html.matchAll(/<[a-z]+[^>]*[\s"]bg-feixe[\s"][^>]*>/g)].map((m) => m[0]);
      expect(comFeixe.filter((t) => !t.includes('data-variant="primario"'))).toEqual([]);
    }
  });
});
