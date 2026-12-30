import { afterEach, describe, expect, it, vi } from 'vitest';
import { criarHoraPorEnvio, SEM_HORA_LIVRE } from '../horaPorEnvio';

/** RN-84: dois avulsos seguidos nunca levam a mesma hora, nem com o primeiro ainda subindo. */
const VAGAS = ['T16:00', 'T18:00', 'T20:00', 'T22:00'];

function montar(valor = VAGAS[0], buscar?: () => Promise<string>) {
  const campo = { valor };
  const comHora = criarHoraPorEnvio({
    plataforma: 'tiktok_horizontal',
    mudarCampo: (mudar) => { campo.valor = mudar(campo.valor); },
    segurouAHora: (erro) => erro === 'parou no publicar',
    buscar: buscar ?? (async (_rede, emVoo) => VAGAS.find((vaga) => !emVoo.includes(vaga)) ?? ''),
  });
  const enviadas: string[] = [];
  /** Um envio que só termina quando o teste manda. */
  const enviar = (pedida = campo.valor) => {
    let terminar: () => void = () => {};
    let falhar: (erro: unknown) => void = () => {};
    const fim = comHora(pedida, (hora) => {
      enviadas.push(hora);
      return new Promise<void>((ok, erro) => { terminar = ok; falhar = erro; });
    });
    fim.catch(() => undefined);
    return { fim, terminar: () => terminar(), falhar: (erro: unknown) => falhar(erro) };
  };
  return { campo, enviadas, enviar };
}
const assentar = () => new Promise((ok) => setTimeout(ok, 0));

describe('a hora de cada envio avulso', () => {
  it('o campo passa para a próxima vaga com o primeiro ainda subindo', async () => {
    const { campo, enviadas, enviar } = montar();
    enviar();
    await assentar();
    expect(campo.valor).toBe('T18:00');
    enviar();
    await assentar();
    expect(enviadas).toEqual(['T16:00', 'T18:00']);
    expect(campo.valor).toBe('T20:00');
  });

  it('três cliques antes de o campo mudar também saem com horas diferentes', async () => {
    const { campo, enviadas, enviar } = montar();
    enviar('T16:00');
    enviar('T16:00');
    enviar('T16:00');
    await assentar();
    expect(enviadas).toEqual(['T16:00', 'T18:00', 'T20:00']);
    expect(campo.valor).toBe('T22:00');
  });

  it('o envio que falha devolve a hora ao campo, a digitada inclusive', async () => {
    const { campo, enviar } = montar('T09:35');
    const envio = enviar();
    await assentar();
    expect(campo.valor).toBe('T16:00');
    envio.falhar('sem capa');
    await expect(envio.fim).rejects.toBe('sem capa');
    expect(campo.valor).toBe('T09:35');
  });

  it('a recusa que chega antes da próxima vaga não deixa o campo andar', async () => {
    const { campo, enviar } = montar('T09:35');
    enviar().falhar('sem capa');
    await assentar();
    expect(campo.valor).toBe('T09:35');
  });

  it('parado depois do clique em Publicar, a hora não volta: o post pode ter saído', async () => {
    const { campo, enviar } = montar();
    const envio = enviar();
    await assentar();
    envio.falhar('parou no publicar');
    await assentar();
    expect(campo.valor).toBe('T18:00');
  });

  it('o campo que voltou à hora de quem ainda sobe não a repete', async () => {
    const { campo, enviadas, enviar } = montar();
    enviar();
    await assentar();
    campo.valor = 'T16:00'; // o modal reabriu, e o servidor ainda não sabia do primeiro
    enviar();
    await assentar();
    expect(enviadas).toEqual(['T16:00', 'T18:00']);
  });

  it('a busca que falhou é refeita no clique seguinte', async () => {
    let tentativas = 0;
    const { enviadas, enviar } = montar('T16:00', async () => {
      tentativas += 1;
      if (tentativas === 1) throw new Error('sem rede');
      return 'T18:00';
    });
    enviar();
    await assentar();
    enviar();
    await assentar();
    expect(enviadas).toEqual(['T16:00', 'T18:00']);
  });

  it('sem próxima vaga, recusa em vez de repetir a hora', async () => {
    const { enviadas, enviar } = montar('T16:00', async () => '');
    enviar();
    await assentar();
    await expect(enviar().fim).rejects.toThrow(SEM_HORA_LIVRE);
    expect(enviadas).toEqual(['T16:00']);
  });

  it('a data que o operador digitou depois do clique fica', async () => {
    const { campo, enviar } = montar();
    enviar();
    campo.valor = 'T11:00';
    await assentar();
    expect(campo.valor).toBe('T11:00');
  });

  it('sem data, publica na hora e não mexe no campo; sem vaga, o campo não esvazia', async () => {
    const semData = montar('');
    semData.enviar();
    await assentar();
    expect(semData.enviadas).toEqual(['']);
    expect(semData.campo.valor).toBe('');

    const cheio = montar('T16:00');
    VAGAS.forEach((vaga) => cheio.enviar(vaga));
    await assentar();
    expect(cheio.campo.valor).not.toBe('');
  });
});

describe('a vaga que ninguém levou', () => {
  afterEach(() => { vi.unstubAllEnvs(); vi.unstubAllGlobals(); });

  it('pede uma vaga a mais que os envios em andamento e pula as horas deles', async () => {
    vi.resetModules();
    vi.stubEnv('VITE_API_URL', 'http://api.test/api');
    const corpos: { alvos: string[] }[] = [];
    vi.stubGlobal('fetch', async (pedido: Request) => {
      const corpo = (await pedido.json()) as { alvos: string[] };
      corpos.push(corpo);
      // O ritmo subiu com mais um: a segunda vaga é a hora que já está subindo.
      const itens = ['T15:00', 'T16:00'].slice(0, corpo.alvos.length).map((agendar_para) => ({ agendar_para }));
      return new Response(JSON.stringify({ itens }), { status: 200, headers: { 'Content-Type': 'application/json' } });
    });
    const { vagaLivreDe: buscar } = await import('../horaPorEnvio');

    expect(await buscar('tiktok_horizontal', ['T16:00'])).toBe('T15:00');
    expect(new Set(corpos[0].alvos).size).toBe(2);
  });
});
