/** O bruto está sendo gerado ('cortando' é o valor que o backend envia). */
export const brutoEmAndamento = (status?: string) => status === 'processando' || status === 'cortando';
