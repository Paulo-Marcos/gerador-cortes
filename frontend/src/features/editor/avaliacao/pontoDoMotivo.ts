/** D-1344: o `?ponto=` com que a Pós abre a tela de corte; `undefined` sem ele ou ilegível. */
export function pontoPedido(busca: URLSearchParams): number | undefined {
  const texto = busca.get('ponto');
  const seg = texto ? Number(texto) : NaN;
  return Number.isFinite(seg) ? seg : undefined;
}
