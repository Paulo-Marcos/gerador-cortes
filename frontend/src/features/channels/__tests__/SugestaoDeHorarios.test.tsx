import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import type { DesempenhoDoCanal, ResultadoDaFaixa, SugestaoDoDestino } from '../api/sugestoes';
import { SugestaoDeHorarios } from '../SugestaoDeHorarios';
import {
  falarDoCanal,
  falarDoResultado,
  falarDosQueFicaramFora,
  horariosDoDia,
  horasSemDado,
  mesmosHorarios,
  nomeDosDias,
  seloDaOrigem,
} from '../sugestaoDeHorarios';

/** RN-86: o que a tela diz da sugestão, e o que ela não deixa concluir. */
const DIAS = ['segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo'];
const TODOS = [0, 1, 2, 3, 4, 5, 6];
const ATUAL = {
  blocos: ['12:00', '18:00'],
  itens_por_bloco: 4,
  teto_por_dia: 8,
  intervalo_minimo_min: 15,
  dias_ativos: TODOS,
};
const SUGERIDO = {
  blocos: ['12:00', '13:30', '15:00'],
  itens_por_bloco: 1,
  teto_por_dia: 3,
  intervalo_minimo_min: 90,
  dias_ativos: TODOS,
};

const resultado = (
  situacao: ResultadoDaFaixa['situacao'],
  extra: Partial<ResultadoDaFaixa> = {},
): ResultadoDaFaixa => ({
  situacao,
  videos: situacao === 'sem_dado' ? 0 : 40,
  dias: situacao === 'sem_dado' ? 0 : 10,
  diferenca: null,
  minimo: null,
  maximo: null,
  ...extra,
});

const canalCom = (porHora: Record<number, ResultadoDaFaixa>): DesempenhoDoCanal => ({
  videos: 1200,
  sem_base: 0,
  hora_incerta: 0,
  dias_da_medida: 28,
  horas: Array.from({ length: 24 }, (_, h) => ({
    inicio: h,
    fim: h + 1,
    resultado: porHora[h] ?? resultado('sem_dado'),
    horas_usadas: porHora[h] ? [h] : [],
  })),
  dias: [
    { dias_da_semana: [0, 1, 2, 3, 4], resultado: resultado('sem_diferenca') },
    { dias_da_semana: [5, 6], resultado: resultado('poucos_dados') },
  ],
});

const sugestao = (extra: Partial<SugestaoDoDestino> = {}): SugestaoDoDestino => ({
  destino: 'youtube',
  parametros: SUGERIDO,
  origem: 'grade',
  grade_aproximada: false,
  canal: null,
  estudo: {
    fonte: 'Fonte X',
    url: 'https://exemplo.com/estudo',
    lido_em: '2026-12-27',
    resumo: 'De manhã.',
    frequencia: 'No máximo 3 avisos em 24 horas.',
  },
  maximo_hoje: 12,
  maximo_sugerido: 12,
  ...extra,
});

const desenhar = (s: SugestaoDoDestino, atual = ATUAL, noFormulario = atual) =>
  renderToStaticMarkup(
    <SugestaoDeHorarios rotulo="YouTube" atual={atual} noFormulario={noFormulario} sugestao={s} diasDaSemana={DIAS} onUsar={vi.fn()} />,
  );

describe('de onde veio a sugestão', () => {
  it('diz a origem, com os vídeos do canal e a aproximação fora do YouTube', () => {
    const canal = canalCom({});
    expect(seloDaOrigem(sugestao({ origem: 'canal', canal }))).toBe('do seu canal (1.200 vídeos)');
    expect(seloDaOrigem(sugestao())).toBe('da grade do público');
    expect(seloDaOrigem(sugestao({ grade_aproximada: true }))).toContain('aproximação');
    expect(seloDaOrigem(sugestao({ origem: 'estudos' }))).toBe('de estudos externos');
  });

  it('sem diferença clara não vira "são iguais" e manda para a próxima fonte', () => {
    const frase = falarDoCanal(canalCom({ 12: resultado('sem_diferenca') }));
    expect(frase).toContain('nenhum horário se destacou com clareza');
    expect(frase).toContain('só enxerga diferença grande');
    expect(frase).toContain('próxima fonte');
  });

  it('nos Reels a medida é aos 7 dias, e o texto acompanha', () => {
    const vazio = { videos: 0, sem_base: 0, hora_incerta: 0, dias_da_medida: 7, horas: [], dias: [] };
    expect(falarDoCanal(vazio)).toContain('medido aos 7 dias');
  });

  it('separa rede sem leitura, canal sem vídeo e amostra pequena', () => {
    expect(falarDoCanal(null)).toContain('não lê o desempenho');
    expect(falarDoCanal({ ...canalCom({}), videos: 0 })).toContain('ainda não tem nesta rede vídeo medido aos 28 dias');
    expect(falarDoCanal(canalCom({ 12: resultado('poucos_dados') }))).toContain('faltam dias');
  });

  it('conta os vídeos que ficaram fora e por quê', () => {
    const canal = canalCom({});
    expect(falarDosQueFicaramFora(canal)).toBeNull();
    const frase = falarDosQueFicaramFora({ ...canal, sem_base: 20, hora_incerta: 3 });
    expect(frase).toContain('20 sem vídeos anteriores');
    expect(frase).toContain('3 que subiram sem agendamento');
  });
});

describe('a leitura do canal', () => {
  it('mostra a diferença com a margem, e nunca número sem amostra', () => {
    const cheio = resultado('acima', { diferenca: 28.8, minimo: 1.6, maximo: 60.3 });
    expect(falarDoResultado(cheio)).toBe('acima · +29% (de +2% a +60%)');
    expect(falarDoResultado(resultado('poucos_dados'))).toBe('poucos dados');
    const quaseZero = resultado('sem_diferenca', { diferenca: -0.3, minimo: -6, maximo: 5 });
    expect(falarDoResultado(quaseZero)).toBe('sem diferença clara · 0% (de -6% a +5%)');
  });

  it('hora nunca usada é sem dado, junta com as vizinhas', () => {
    const canal = canalCom({ 12: resultado('sem_diferenca'), 18: resultado('sem_diferenca') });
    expect(horasSemDado(canal)).toBe('0h–12h, 13h–18h, 19h–24h');
  });

  it('na faixa larga, a hora que não teve vídeo também é sem dado', () => {
    const faixa = { inicio: 12, fim: 16, resultado: resultado('abaixo'), horas_usadas: [12, 14] };
    expect(horasSemDado({ ...canalCom({}), horas: [faixa] })).toBe('0h–12h, 13h–14h, 15h–24h');
  });

  it('nomeia o dia sozinho e os grupos', () => {
    expect(TODOS.slice(0, 1).map((d) => nomeDosDias([d], DIAS))).toEqual(['segunda']);
    expect(nomeDosDias([0, 1, 2, 3, 4], DIAS)).toBe('dias úteis');
    expect(nomeDosDias([5, 6], DIAS)).toBe('fim de semana');
  });
});

describe('o cartão', () => {
  it('põe o de hoje e o sugerido lado a lado, com o botão de aceitar', () => {
    const html = desenhar(sugestao());
    expect(html).toContain(horariosDoDia(ATUAL));
    expect(html).toContain('12:00, 13:30, 15:00 · até 3 por dia');
    expect(html).toContain('Usar estes horários');
  });

  it('com o mapa de fábrica, diz que é o padrão e convida a gravar o do canal', () => {
    const html = desenhar(sugestao({ origem: 'grade_padrao' }));
    expect(html).toContain('mapa de público padrão');
    expect(html).toContain('grave a do seu canal');
    expect(desenhar(sugestao())).not.toContain('grave a do seu canal');
  });

  it('não oferece trocar pelo que já se usa, mesmo com outro intervalo', () => {
    const atual = { ...SUGERIDO, intervalo_minimo_min: 60 };
    expect(mesmosHorarios(atual, SUGERIDO)).toBe(true);
    const html = desenhar(sugestao(), atual);
    expect(html).toContain('Você já usa estes horários');
    expect(html).not.toContain('Usar estes horários');
  });

  it('aceita a sugestão, diz que falta salvar', () => {
    const html = desenhar(sugestao(), ATUAL, SUGERIDO);
    expect(html).toContain('Preenchido abaixo. Confira e clique em Salvar YouTube.');
    expect(html).not.toContain('Usar estes horários');
  });

  it('avisa antes do clique quando a fila grande deixa de acelerar', () => {
    const html = desenhar(sugestao({ maximo_sugerido: 8 }));
    expect(html).toContain('hoje o app publica até 12 por dia');
    expect(html).toContain('o limite é 8');
    expect(desenhar(sugestao())).not.toContain('fila grande');
    const desligado = sugestao({ maximo_hoje: null, maximo_sugerido: null });
    expect(desenhar(desligado)).not.toContain('fila grande');
  });

  it('traz a fonte com link e data, o teto de avisos e o aviso de causa', () => {
    const html = desenhar(sugestao({ canal: canalCom({ 12: resultado('sem_diferenca') }) }));
    expect(html).toContain('href="https://exemplo.com/estudo"');
    expect(html).toContain('27/12/2026');
    expect(html).toContain('No máximo 3 avisos em 24 horas');
    expect(html).toContain('Relação não é causa');
  });
});
