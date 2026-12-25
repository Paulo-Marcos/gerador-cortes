import { describe, expect, it } from 'vitest';
import { statusExportPendente } from '@/features/publicacao/statusExport';
import { estadoDaLinha, primarioDaLinha } from '../acoesDaLinha';
import { linhaPassaNoFiltro } from '../cortesDoWorkspace';
import { estadoNoMapa, seloDoCorte } from '../leituraDoMapa';
import { barraDoWorkspace, proximaAcaoDaLive } from '../rodapeDoWorkspace';
import { buildStatusPills } from '../StatusPills';
import type { Corte, StatusExportCorte } from '@/types/models';
import { montarTira, resumoDaLinha, textoDaProxima } from '@/upgrade/tiraDoCorte';
import { trilhaDaLive } from '@/upgrade/trilhaDaLive';
import { estaAgendado, estaNoAr } from '@/lib/statusDoCorte';

// O envio agendado grava a URL e a data juntas. A tela só olhava a URL, então o corte que
// ninguém ainda podia ver aparecia como "No ar", e "agendados" nunca passava de zero.

const FUTURO = '2999-01-01T15:00:00Z';
const PASSADO = '2020-01-01T15:00:00Z';
const enviado = (id: string, data?: string): StatusExportCorte => ({
  ...statusExportPendente({ corte_id: id, numero: 1, titulo: id }),
  video_pronto: true,
  thumbnail_pronta: true,
  titulo_youtube: 'T',
  pronto_publicar: true,
  youtube_url_publicado: 'https://youtu.be/x',
  ...(data ? { youtube_scheduled_at: data } : {}),
});
const agendado = enviado('ag', FUTURO);
const vencido = enviado('ve', PASSADO);
const semData = enviado('sd');
const corte = { id: 'c', status: 'processado' } as Corte;

describe('a data decide: futura é agendado, passada é no ar', () => {
  it('separa os dois estados, e o corte está sempre em um só', () => {
    for (const s of [agendado, vencido, semData]) expect(estaAgendado(s)).toBe(!estaNoAr(s));
    expect([agendado, vencido, semData].map((s) => estaAgendado(s))).toEqual([true, false, false]);
  });

  it('a data chegando, o corte passa a estar no ar', () => {
    const hora = Date.parse(FUTURO);
    expect([hora - 1, hora].map((agora) => estaNoAr(agendado, agora))).toEqual([false, true]);
  });

  it('sem fuso a hora é UTC, e com fuso é a dele: a mesma leitura do backend', () => {
    const meioDiaUtc = Date.parse('2026-01-10T12:00:00Z');
    expect(estaAgendado(enviado('a', '2026-01-10T12:00:01'), meioDiaUtc)).toBe(true);
    expect(estaAgendado(enviado('a', '2026-01-10T11:59:59'), meioDiaUtc)).toBe(false);
    expect(estaAgendado(enviado('a', '2026-01-10T10:00:00-03:00'), meioDiaUtc)).toBe(true);
  });

  it('data ilegível conta como no ar; sem envio não é nem um nem outro', () => {
    expect(estaNoAr(enviado('a', 'amanhã'))).toBe(true);
    const sem = { ...agendado, youtube_url_publicado: '' };
    expect([estaAgendado(sem), estaNoAr(sem)]).toEqual([false, false]);
  });
});

describe('a linha do corte agendado', () => {
  const nada = () => undefined;
  const acoes = { abrirNoYoutube: nada } as unknown as Parameters<typeof primarioDaLinha>[1];

  it('o selo diz Agendado, e o do vencido diz No ar', () => {
    expect([agendado, vencido].map((s) => seloDoCorte(estadoDaLinha(corte, s)).texto)).toEqual(['Agendado', 'No ar']);
  });

  it('o botão não afirma "No ar"', () => {
    expect(primarioDaLinha(estadoDaLinha(corte, agendado), acoes).texto).toBe('Ver no YouTube');
  });

  it('no mapa segue como trabalho pronto, igual ao que já está no ar', () => {
    expect(estadoNoMapa('agendado')).toBe(estadoNoMapa('publicado'));
  });

  it('a tira e a dica do YouTube também dizem agendado', () => {
    expect(resumoDaLinha(montarTira(agendado))).toBe('agendado');
    expect(resumoDaLinha(montarTira(vencido))).toBe('no ar');
    const fechada = { ...montarTira(agendado), proxima: undefined };
    expect(textoDaProxima(fechada)).toBe('agendado');
    const dica = (s: StatusExportCorte) => buildStatusPills(s).find((p) => p.label === 'YouTube')?.hint;
    expect([dica(agendado), dica(vencido)]).toEqual(['Agendado no YouTube', 'Publicado no YouTube']);
  });

  it('o filtro "No ar" não traz o agendado', () => {
    expect([agendado, vencido].map((status) => linhaPassaNoFiltro(status, '', true))).toEqual([false, true]);
  });
});

describe('a live com cortes agendados', () => {
  const live = (statusList: StatusExportCorte[]) => ({
    cortes: statusList.map((s, i) => ({ id: s.corte_id, numero: i + 1, status: 'processado' as const })),
    statusList,
    prontidao: { total: 0, liberado: false, detalhe: '' },
    arquivosLimpos: false,
    carregando: false,
    analisando: false,
    statusDoProjeto: 'analisado' as const,
  });
  const nada = { analisar() {}, aprovarPropostos() {}, renderizar() {}, publicar() {} };
  const rodape = (lista: StatusExportCorte[]) => barraDoWorkspace(proximaAcaoDaLive(live(lista)), nada)?.primario.texto;

  it('o rodapé só diz "Tudo no ar" quando está tudo no ar', () => {
    expect(rodape([vencido, semData])).toBe('Tudo no ar');
    expect(rodape([agendado])).toBe('Tudo agendado');
    expect(rodape([agendado, vencido])).toBe('Tudo no ar ou agendado');
  });

  it('a etapa Publicado da trilha conta só o que está no ar', () => {
    const dados = { ...live([agendado, vencido]), exportados: [agendado, vencido] };
    const etapa = trilhaDaLive('projeto', 'p1', null, dados).find((e) => e.id === 'publicado');
    expect(JSON.stringify(etapa)).toContain('1 de 2');
  });
});
