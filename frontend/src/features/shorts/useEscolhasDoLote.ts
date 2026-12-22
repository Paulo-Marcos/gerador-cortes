// D-1208: o que o operador escolhe no "Publicar em lote", num lugar só — para saber se
// há escolha a perder ao sair e para o "Descartar" voltar ao começo. Onde o modal fica
// montado (a prateleira do corte), o estado sobrevivia ao fechar.
import { useState } from 'react';
import { PADROES_DO_LOTE } from './padroesDoLote';

function escolhasAoAbrir(selecaoInicial: string[] | undefined, plataformasIniciais: string[] | undefined) {
  return {
    selecionados: selecaoInicial ?? [],
    plataformas: plataformasIniciais ?? ['youtube_shorts'],
    // D-564 onda 2 / D-1011: como os robôs sobem. Nascem ligados (PADROES_DO_LOTE),
    // e o operador desliga por lote.
    tiktokAssistido: PADROES_DO_LOTE.tiktokAssistido,
    instagramAssistido: PADROES_DO_LOTE.instagramAssistido,
    publicarSozinho: PADROES_DO_LOTE.publicarSozinho,
    // D-580/D-908/D-1011: nasce em "distribuir" (horários do canal). A data única só
    // nasce quando o operador a escolhe, na grade de 5 minutos do TikTok.
    modo: PADROES_DO_LOTE.modo,
    agendarPara: '',
    // D-590: nasce desligado pelo mesmo motivo do "publicar sozinho" — subir de
    // novo o que já está no ar cria um segundo vídeo, e isso tem de ser pedido.
    republicar: false,
    // RN-51: desligado, o vídeo sem capa é pulado; publicar assim tem de ser pedido.
    semCapa: false,
  };
}

type Escolhas = ReturnType<typeof escolhasAoAbrir>;

/** Marcar na ordem do clique não é mudar: a seleção se compara sem ordem. */
function comparavel(e: Escolhas) {
  return JSON.stringify({ ...e, selecionados: [...e.selecionados].sort(), plataformas: [...e.plataformas].sort() });
}

export function useEscolhasDoLote(selecaoInicial?: string[], plataformasIniciais?: string[]) {
  // A partida é a da abertura: as redes que faltam mudam a cada publicação concluída.
  const [partida] = useState(() => escolhasAoAbrir(selecaoInicial, plataformasIniciais));
  const [escolhas, setEscolhas] = useState(partida);

  const mudar = <C extends keyof Escolhas>(campo: C, valor: Escolhas[C] | ((atual: Escolhas[C]) => Escolhas[C])) =>
    setEscolhas((atual) => ({
      ...atual,
      [campo]: typeof valor === 'function' ? valor(atual[campo]) : valor,
    }));

  return {
    ...escolhas,
    mudar,
    mudou: comparavel(escolhas) !== comparavel(partida),
    zerar: () => setEscolhas(partida),
  };
}
