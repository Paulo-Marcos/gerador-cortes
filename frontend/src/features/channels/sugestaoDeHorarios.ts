// RN-86: a sugestão de horários em palavras. A conta e a escolha vêm do backend; aqui só se
// diz de onde a sugestão veio, com que força, e o que os números não provam.
import type { ParametrosDoDestino } from './api/escalonamento';
import type { DesempenhoDoCanal, ResultadoDaFaixa, SugestaoDoDestino } from './api/sugestoes';

const porcento = (n: number) =>
  `${n.toLocaleString('pt-BR', { maximumFractionDigits: 0, signDisplay: 'exceptZero' })}%`;
const contar = (n: number, um: string, varios: string) =>
  `${n.toLocaleString('pt-BR')} ${n === 1 ? um : varios}`;

export function seloDaOrigem({ origem, canal, grade_aproximada }: SugestaoDoDestino): string {
  switch (origem) {
    case 'canal':
      return `do seu canal (${contar(canal?.videos ?? 0, 'vídeo', 'vídeos')})`;
    case 'grade':
      return grade_aproximada
        ? 'da grade do público (lida no YouTube: aproximação)'
        : 'da grade do público';
    case 'grade_padrao':
      return 'do mapa de público padrão (canal de tarde e noite, lido em outubro de 2026)';
    case 'estudos':
      return 'de estudos externos';
  }
}

/** Como o dia fica: "12:00, 18:00 · 4 por bloco de 15 em 15 min · até 8 por dia". */
export function horariosDoDia(p: ParametrosDoDestino): string {
  const grupo =
    p.itens_por_bloco > 1 ? ` · ${p.itens_por_bloco} por bloco, de ${p.intervalo_minimo_min} em ${p.intervalo_minimo_min} min` : '';
  return `${p.blocos.join(', ')}${grupo} · até ${p.teto_por_dia} por dia`;
}

/** O ritmo que sai é o mesmo; o intervalo só conta quando há mais de um item por bloco. */
export function mesmosHorarios(a: ParametrosDoDestino, b: ParametrosDoDestino): boolean {
  return (
    a.itens_por_bloco === b.itens_por_bloco &&
    a.teto_por_dia === b.teto_por_dia &&
    a.blocos.join() === b.blocos.join()
  );
}

/** O que o desempenho do canal disse; `null` na rede de que o app não lê desempenho. */
export function falarDoCanal(canal: DesempenhoDoCanal | null): string {
  if (!canal) return 'O app ainda não lê o desempenho dos seus vídeos nesta rede.';
  if (canal.videos === 0) {
    return `Seu canal ainda não tem nesta rede vídeo medido aos ${canal.dias_da_medida} dias com o que comparar.`;
  }
  const quantos = contar(canal.videos, 'vídeo medido', 'vídeos medidos');
  const situacoes = new Set(canal.horas.map((h) => h.resultado.situacao));
  if (situacoes.has('acima') || situacoes.has('abaixo')) {
    return `Em ${quantos}, alguns horários renderam diferente dos outros. A sugestão favorece os que ficaram acima e evita os que ficaram abaixo.`;
  }
  if (situacoes.has('sem_diferenca')) {
    return `Em ${quantos}, nenhum horário se destacou com clareza. A conta só enxerga diferença grande, então isso não quer dizer que são iguais; a sugestão vem da próxima fonte.`;
  }
  return `Com ${quantos}, ainda faltam dias em cada horário para comparar; a sugestão vem da próxima fonte.`;
}

/** Os vídeos medidos que ficaram fora da conta, e por quê. */
export function falarDosQueFicaramFora({ sem_base, hora_incerta }: DesempenhoDoCanal): string | null {
  const partes = [
    sem_base > 0 && `${sem_base} sem vídeos anteriores com que comparar`,
    hora_incerta > 0 &&
      `${hora_incerta} que subiram sem agendamento, porque o YouTube pode não dizer a hora em que foram ao ar`,
  ].filter(Boolean);
  return partes.length ? `Fora da conta: ${partes.join('; ')}.` : null;
}

const SITUACAO: Record<ResultadoDaFaixa['situacao'], string> = {
  acima: 'acima',
  abaixo: 'abaixo',
  sem_diferenca: 'sem diferença clara',
  poucos_dados: 'poucos dados',
  sem_dado: 'sem dado',
};

export function falarDoResultado({ situacao, diferenca, minimo, maximo }: ResultadoDaFaixa): string {
  if (diferenca === null || minimo === null || maximo === null) return SITUACAO[situacao];
  return `${SITUACAO[situacao]} · ${porcento(diferenca)} (de ${porcento(minimo)} a ${porcento(maximo)})`;
}

/** As horas nunca usadas numa linha só, juntando as vizinhas: "0h–12h, 13h–18h". */
export function horasSemDado({ horas }: DesempenhoDoCanal): string {
  const trechos: [number, number][] = [];
  const usadas = new Set(horas.flatMap((faixa) => faixa.horas_usadas));
  for (let hora = 0; hora < 24; hora++) {
    if (usadas.has(hora)) continue;
    const ultimo = trechos.at(-1);
    if (ultimo && ultimo[1] === hora) ultimo[1] = hora + 1;
    else trechos.push([hora, hora + 1]);
  }
  return trechos.map(([inicio, fim]) => `${inicio}h–${fim}h`).join(', ');
}

export function nomeDosDias(dias: number[], diasDaSemana: string[]): string {
  if (dias.length === 1) return diasDaSemana[dias[0]] ?? String(dias[0]);
  return dias.includes(0) ? 'dias úteis' : 'fim de semana';
}

/** O que os horários sugeridos tiram da fila grande (RN-84), ou `null` se não tiram nada. */
export function falarDaFilaGrande({
  maximo_hoje: hoje,
  maximo_sugerido: sugerido,
}: SugestaoDoDestino): string | null {
  if (hoje === null || sugerido === null || sugerido >= hoje) return null;
  return `Com a fila grande, hoje o app publica até ${hoje} por dia. Com estes horários o limite é ${sugerido}: com os vídeos espalhados, sobra menos espaço para os extras.`;
}
