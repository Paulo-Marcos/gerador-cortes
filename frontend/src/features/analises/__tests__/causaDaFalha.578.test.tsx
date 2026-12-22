import { readFileSync } from 'node:fs';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import type { LlmCall } from '@/features/ia';
import { nomeDaCausa } from '../causaDaFalha';
import { CausaDaFalha, LlmCallsTab } from '../LlmCallsTab';

// #578: a aba "Chamadas de IA" diz por que cada chamada falhou, e não só o nome da exceção.

const FALHA: LlmCall = {
  id: '1',
  ts: '2026-12-22T10:00:00Z',
  sucesso: false,
  erro_tipo: 'ClaudeCliError',
  erro_causa: 'codigo_de_saida',
  erro_mensagem: 'Claude CLI saiu com código 7.',
  erro_codigo_saida: 7,
  erro_stderr: 'motivo no fim',
} as LlmCall;

const ANTIGA = {
  ...FALHA,
  erro_causa: null,
  erro_mensagem: null,
  erro_codigo_saida: null,
  erro_stderr: null,
};

function desenharAba(chamadas: LlmCall[]) {
  const cliente = new QueryClient();
  cliente.setQueryData(['analises', 'llm-calls', 100], { chamadas });
  return renderToStaticMarkup(
    <QueryClientProvider client={cliente}>
      <LlmCallsTab />
    </QueryClientProvider>,
  );
}

describe('a causa da falha na aba Chamadas de IA', () => {
  it('na lista, o selo traz a causa no lugar do nome da exceção', () => {
    const html = desenharAba([FALHA]);
    expect(html).toContain('o CLI saiu com erro');
    expect(html).toContain('title="Claude CLI saiu com código 7."');
    expect(html).not.toContain('ClaudeCliError');
  });

  it('aberta, a chamada mostra a mensagem, o código de saída e o fim do stderr', () => {
    const html = renderToStaticMarkup(<CausaDaFalha call={FALHA} />);
    expect(html).toContain('Claude CLI saiu com código 7.');
    expect(html).toContain('Código de saída: 7');
    expect(html).toContain('motivo no fim');
  });

  it('a falha de antes desta gravação segue legível, só com o tipo', () => {
    expect(desenharAba([ANTIGA])).toContain('ClaudeCliError');
    const html = renderToStaticMarkup(<CausaDaFalha call={ANTIGA} />);
    expect(html).toContain('ClaudeCliError');
    expect(html).not.toContain('Código de saída');
  });

  it('a chamada que deu certo não fala de causa', () => {
    expect(renderToStaticMarkup(<CausaDaFalha call={{ ...FALHA, sucesso: true }} />)).toBe('');
  });

  it('toda causa que o backend grava tem nome na tela', () => {
    const fonte = readFileSync('../backend/app/infrastructure/causa_da_falha.py', 'utf-8');
    const causas = [...fonte.matchAll(/^[A-Z_]+ = "([a-z_]+)"$/gm)].map((m) => m[1]);
    expect(causas.length).toBeGreaterThan(5);
    for (const causa of causas) {
      expect(nomeDaCausa({ erro_causa: causa, erro_tipo: null }), causa).not.toBe(causa);
    }
  });
});
