import { describe, expect, it } from 'vitest';
import { ErroDaApi } from '@/shared/api/problem';
import { mensagemErro } from '../mensagemErro';

// D-1297: o backend respondeu, mas com erro. O operador lê a frase do `detail`, nunca o
// envelope "<status> <texto em inglês> — <corpo>" (os dois primeiros casos são da auditoria).

const resposta = (status: number, texto: string, corpo: string) => new ErroDaApi(status, corpo, texto);
const ler = (erro: unknown) => mensagemErro(erro, 'padrão');

describe('D-1297 · a resposta de erro do backend em português', () => {
  it.each([
    [500, 'Internal Server Error', 'youtube_api_key não configurada no .env'],
    [502, 'Bad Gateway', 'youtube_channel_id não configurado no canal ativo'],
  ])('%s %s mostra só o detail', (status, texto, detail) => {
    expect(ler(resposta(status, texto, JSON.stringify({ detail })))).toBe(detail);
  });

  it('a lista de validação do FastAPI vira as frases dela', () => {
    const detail = [{ msg: 'campo obrigatório' }, { msg: 'tipo errado' }];
    expect(ler(resposta(422, 'Unprocessable', JSON.stringify({ detail })))).toBe('campo obrigatório; tipo errado');
  });

  it.each([
    ['a recusa do robô de publicação', { mensagem: 'Faça login no TikTok.', passo: 'sessao' }, 'Faça login no TikTok.'],
    ['o render já em andamento', { message: 'Pipeline ja em execucao.', progress: {} }, 'Pipeline ja em execucao.'],
  ])('%s: o detail em objeto mostra a mensagem dele', (_caso, detail, frase) => {
    expect(ler(resposta(422, 'Unprocessable', JSON.stringify({ detail })))).toBe(frase);
  });

  it.each([
    ['sem corpo', ''],
    ['corpo que não é JSON', 'Internal Server Error'],
    ['página de erro em HTML', '<html><body>Bad Gateway</body></html>'],
    ['JSON sem detail', '{"erro":1}'],
    ['detail vazio', '{"detail":""}'],
    ['detail nulo', '{"detail":null}'],
    ['detail que é um objeto sem mensagem', '{"detail":{"passo":"x"}}'],
    ['JSON que é só null', 'null'],
  ])('%s: diz que o backend respondeu com erro, com o número para o log', (_caso, corpo) => {
    expect(ler(resposta(500, 'Internal Server Error', corpo))).toBe('O backend respondeu com erro (500).');
  });
});
