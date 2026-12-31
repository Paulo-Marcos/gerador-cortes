import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import type { ApontamentoBruto, AvaliacaoBruto } from '../api/avaliacaoBruto';
import { ListaDeMotivos, type IdasDoMotivo } from '../ListaDeMotivos';
import { pontoNaTelaDeCorte } from '../temposDoMotivo';

// RN-80: cada motivo com o tempo da Pós e o da tela de corte, e o porquê quando um falta.

const motivo = (muda: Partial<ApontamentoBruto> = {}): ApontamentoBruto => ({
  tipo: 'emenda_abrupta',
  rotulo: 'Emenda abrupta',
  gravidade: 'media',
  momento: '09:07',
  descricao: 'A frase começa no meio.',
  live_seg: 7310.3,
  momento_na_live_seg: 7312.3,
  momento_no_bruto_seg: 547,
  sem_momento_no_bruto: null,
  ...muda,
});

function desenhar(itens: ApontamentoBruto[], nota: Partial<AvaliacaoBruto> = {}, idas: Partial<IdasDoMotivo> = {}) {
  const avaliacao = { id: 'av-1', corte_id: 'c1', projeto_id: 'p1', apontamentos: itens, ...nota } as AvaliacaoBruto;
  return renderToStaticMarkup(
    <MemoryRouter>
      <ListaDeMotivos avaliacao={avaliacao} inicioSeg={6500} onIrAoPonto={vi.fn()} {...idas} />
    </MemoryRouter>,
  );
}
const texto = (html: string) =>
  html
    .split('<')
    .map((parte) => parte.slice(parte.indexOf('>') + 1))
    .join('');

describe('RN-80 · os dois tempos', () => {
  it('cada tempo é um botão, com o nome do relógio e o tempo da live na dica', () => {
    const html = desenhar([motivo()]);
    expect(texto(html)).toContain('Emenda abrupta: Na Pós 09:07');
    expect(texto(html)).toContain('Emenda abrupta: No corte 13:32');
    expect(html).toContain('02:01:52 da live');
  });

  it('o da Pós abre a Pós neste motivo desta nota', () => {
    const html = desenhar([motivo(), motivo()]);
    expect(html).toContain('href="/projetos/p1/post-production?corte=c1&amp;nota=av-1&amp;motivo=0"');
    expect(html).toContain('href="/projetos/p1/post-production?corte=c1&amp;nota=av-1&amp;motivo=1"');
  });

  it('o da Pós é o do vídeo que está lá, e não o que a nota escreveu para outro bruto', () => {
    const html = texto(desenhar([motivo({ momento_no_bruto_seg: 530 })], { mesmos_trechos: false }));
    expect(html).toContain('Na Pós 08:50');
    expect(html).not.toContain('09:07');
    expect(html).toContain('avaliou o corte com outros trechos removidos');
    expect(desenhar([motivo()], { mesmos_trechos: true })).not.toContain('outros trechos');
  });
});

describe('RN-80 · sem um dos tempos', () => {
  it.each([
    ['removido', 'o trecho foi removido dele'],
    ['video_desconhecido', 'Gere o bruto de novo para ouvir'],
  ] as const)('%s: fica só a tela de corte, e diz por quê', (sem_momento_no_bruto, frase) => {
    const html = texto(desenhar([motivo({ momento_no_bruto_seg: null, sem_momento_no_bruto })]));
    expect(html).not.toContain('Na Pós');
    expect(html).toContain('No corte 13:32');
    expect(html).toContain(frase);
    // O tempo que a nota escreveu é de outro vídeo.
    expect(html).not.toContain('09:07');
  });

  it('motivo sem ponto não tem botão nenhum, e guarda o que a nota escreveu', () => {
    const html = desenhar([
      motivo({ momento: '+00:05', live_seg: null, momento_na_live_seg: null, momento_no_bruto_seg: null, sem_momento_no_bruto: 'sem_tempo' }),
    ]);
    expect(html).not.toMatch(/<button|<a /);
    expect(html).toContain('+00:05');
    expect(html).toContain('A nota não deu um tempo deste vídeo');
    expect(html).not.toContain('Se a nota for antiga');
  });

  it('tempo além do fim do vídeo também não leva à tela de corte', () => {
    expect(pontoNaTelaDeCorte(motivo({ sem_momento_no_bruto: 'sem_tempo' }), 6500)).toBeNull();
  });

  it('a nota antiga se explica uma vez, embaixo da lista', () => {
    const antigo = motivo({ live_seg: null, momento_na_live_seg: null, momento_no_bruto_seg: null, sem_momento_no_bruto: 'nota_antiga' });
    const html = desenhar([antigo, antigo]);
    expect(html).not.toMatch(/<button|<a /);
    expect(html.split('Se a nota for antiga')).toHaveLength(2);
  });

  it('ponto antes do início do corte usa o relógio "No original", que não para em zero', () => {
    expect(pontoNaTelaDeCorte(motivo(), 8000)).toMatchObject({ rotulo: 'No original', tempo: '02:01:52', chegaEm: 7310.3 });
  });
});
