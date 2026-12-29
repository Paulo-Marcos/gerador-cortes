import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { Button } from '@/components/ui/button';
import { assentar, montar } from '@/features/editor/__tests__/domMinimo';
import { dosTipo, elementos, textoDe } from '@/features/editor/__tests__/telaSemDom';
import { settingsApi, type DesempenhoDosReels as Desempenho } from '../api';
import { ContasDosDestinos } from '../ContasDosDestinos';
import {
  CHAVE_DESEMPENHO_DOS_REELS,
  DesempenhoDosReels,
  resumirLeitura,
} from '../DesempenhoDosReels';

vi.mock('@/components/ui/toaster', () => ({ useToast: () => ({ notify: vi.fn() }) }));

// RN-87: a tela diz como está a leitura dos Reels e o que falta para ela funcionar.

const estado = (parcial: Partial<Desempenho> = {}): Desempenho => ({
  situacao: 'ok',
  mensagem: '',
  lendo: false,
  ultima_leitura_em: null,
  medidos: 0,
  aguardando: 0,
  sem_medida: 0,
  arquivo_do_token: 'C:\\app\\instance\\channels\\canal\\instagram_token.json',
  ...parcial,
});

function html(inicial: Desempenho): string {
  const cliente = new QueryClient();
  cliente.setQueryData(CHAVE_DESEMPENHO_DOS_REELS, inicial);
  return renderToStaticMarkup(
    <QueryClientProvider client={cliente}>
      <DesempenhoDosReels />
    </QueryClientProvider>,
  );
}

afterEach(() => vi.restoreAllMocks());

describe('DesempenhoDosReels', () => {
  it('canal sem a API do Instagram não vê nada', () => {
    expect(html(estado({ situacao: 'sem_token' }))).toBe('');
  });

  it('sem permissão, diz o que falta, que publicar funciona e como autorizar', () => {
    const tela = html(
      estado({ situacao: 'falta_permissao', mensagem: 'Falta a permissão X.', sem_medida: 1 }),
    );
    expect(tela).toContain('Falta a permissão X. Publicar Reels continua funcionando.');
    expect(tela).toContain('Como autorizar');
    expect(tela).toContain('instagram_token.json');
    for (const permissao of ['basic', 'content_publish', 'manage_insights']) {
      expect(tela).toContain(`instagram_business_${permissao}`);
    }
    expect(tela).not.toMatch(/todas as permissões/);
    expect(tela).not.toContain('Nenhum Reel');
    expect(tela).not.toContain('Sem medida');
  });

  it('com o token vencido, não promete que publicar funciona', () => {
    const tela = html(estado({ situacao: 'token_recusado', mensagem: 'O token venceu.' }));
    expect(tela).toContain('O token venceu.');
    expect(tela).not.toContain('continua funcionando');
    expect(tela).toContain('Como autorizar');
  });

  it('com o token de outra conta, mostra como trocá-lo', () => {
    const tela = html(estado({ situacao: 'conta_divergente', mensagem: 'É de outra conta.' }));
    expect(tela).toContain('Como autorizar');
    expect(tela).not.toContain('continua funcionando');
  });

  it('com a leitura em dia, resume, explica os sem medida e mostra a hora local', () => {
    const tela = html(
      estado({
        medidos: 4,
        aguardando: 2,
        sem_medida: 1,
        ultima_leitura_em: '2026-12-29T15:00:00',
      }),
    );
    expect(tela).toContain('4 com as views dos 7 primeiros dias, 2 aguardando, 1 sem medida.');
    expect(tela).toContain('fora da conta de horários');
    const local = new Date('2026-12-29T15:00:00Z').toLocaleString('pt-BR', {
      dateStyle: 'short',
      timeStyle: 'short',
    });
    expect(tela).toContain(`Última leitura: ${local}`);
    expect(tela).not.toContain('Como autorizar');
  });

  it('sem conta gravada não oferece a leitura, que não teria o que ler', () => {
    const tela = html(estado({ situacao: 'sem_conta', mensagem: 'Começa depois.' }));
    expect(tela).toContain('Começa depois.');
    expect(tela).not.toContain('<button');
  });

  it('o botão pede a leitura e trava enquanto ela roda', async () => {
    vi.spyOn(settingsApi, 'obterDesempenhoDosReels').mockResolvedValue(estado());
    const ler = vi
      .spyOn(settingsApi, 'lerDesempenhoDosReels')
      .mockResolvedValue(estado({ lendo: true }));
    let arvore: ReactNode;
    function Sonda() {
      arvore = DesempenhoDosReels();
      return null;
    }
    const cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { limpar } = montar(
      <QueryClientProvider client={cliente}>
        <Sonda />
      </QueryClientProvider>,
    );
    await assentar();
    const botao = () => dosTipo(arvore, Button)[0];
    expect(textoDe(botao())).toBe('Ler os Reels agora');
    (botao().props.onClick as () => void)();
    await assentar();
    expect(ler).toHaveBeenCalledTimes(1);
    expect(textoDe(botao())).toBe('Lendo os Reels…');
    expect(botao().props.disabled).toBe(true);
    await limpar();
  });
});

describe('na lista de contas', () => {
  const conta = { conta_id: '1784', nome: '@canal', gravada_em: '' };
  const contas = [
    { ...conta, destino: 'youtube', rotulo: 'YouTube' },
    { ...conta, destino: 'instagram', rotulo: 'Instagram (API)' },
  ];

  it('aparece uma vez só, na linha do Instagram pela API', () => {
    const cliente = new QueryClient();
    cliente.setQueryData(['contas-dos-destinos'], contas);
    cliente.setQueryData(CHAVE_DESEMPENHO_DOS_REELS, estado());
    const tela = renderToStaticMarkup(
      <QueryClientProvider client={cliente}>
        <ContasDosDestinos />
      </QueryClientProvider>,
    );
    expect(tela.match(/Ler os Reels agora/g)).toHaveLength(1);
    expect(tela.indexOf('Ler os Reels agora')).toBeGreaterThan(tela.indexOf('Instagram (API)'));
  });

  it('esquecer a conta manda reler o estado, que deixou de valer', async () => {
    vi.spyOn(settingsApi, 'listarContasDosDestinos').mockResolvedValue(contas);
    vi.spyOn(settingsApi, 'esquecerContaDoDestino').mockResolvedValue([]);
    let arvore: ReactNode;
    function Sonda() {
      arvore = ContasDosDestinos();
      return null;
    }
    const cliente = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const invalidar = vi.spyOn(cliente, 'invalidateQueries');
    const { limpar } = montar(
      <QueryClientProvider client={cliente}>
        <Sonda />
      </QueryClientProvider>,
    );
    await assentar();
    const esquecer = elementos(arvore).filter((e) => e.type === 'button')[1];
    (esquecer.props.onClick as () => void)();
    await assentar();
    expect(invalidar).toHaveBeenCalledWith({ queryKey: CHAVE_DESEMPENHO_DOS_REELS });
    await limpar();
  });
});

describe('resumirLeitura', () => {
  it('conta sem Reels diz isso, em vez de três zeros', () => {
    expect(resumirLeitura(estado())).toBe('Nenhum Reel acompanhado ainda.');
  });
});
