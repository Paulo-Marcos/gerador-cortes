// As chaves de cache que mais de uma feature lê ou invalida. Moram aqui, sem
// depender de nenhuma, para que o editor e o detalhe do projeto não precisem se
// importar um ao outro só para saber o nome de uma query (D-723).

export const corteKey = (id: string) => ['corte', id] as const;
/** O status do bruto; o fim do render também o relê (RN-76). */
export const statusBrutoKey = (id: string) => ['corte', id, 'status-bruto'] as const;
export const metadataKey = (corteId: string) => ['metadado', corteId] as const;
export const conferenciaDaOrigemKey = (id: string, versaoDoCorte: number) =>
  ['conferencia-da-origem', id, versaoDoCorte] as const;
/** As rodadas das cenas (D-1071): seguem a versão do corte, como a conferência. */
export const rodadasDasCenasKey = (id: string, versaoDoCorte: number) =>
  ['rodadas-das-cenas', id, versaoDoCorte] as const;
/** Todas as versões das rodadas do corte, para recarregar de uma vez. */
export const todasAsRodadasDasCenasKey = (id: string) => ['rodadas-das-cenas', id] as const;
export const cortesProjetoKey = (id: string) => ['cortes', 'projeto', id] as const;
export const projetoKey = (id: string) => ['projeto', id] as const;
export const exportStatusKey = (id: string) => ['projeto', id, 'export-status'] as const;
export const cadeiaKey = (id: string) => ['projeto', id, 'cadeia'] as const;

/** Os pedidos que podem começar trabalho com barra de progresso (RN-49, D-1286): o "Refazer
 *  transcrição", os trechos de todos os cortes, quando a legenda não serve, e o "Reiniciar". */
export const pedidosQueTranscrevemKey = (projetoId: string) =>
  ['projeto', projetoId, 'pedidos-que-transcrevem'] as const;

// D-922: a tela de Novidades as lê; o trilho lê o resumo para acender o ponto.
export const novidadesKey = ['novidades', 'lista'] as const;
export const novidadesResumoKey = ['novidades', 'resumo'] as const;
