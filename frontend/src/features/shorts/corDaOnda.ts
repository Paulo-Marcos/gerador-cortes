/** D-1289: a onda tem cor própria (`--cc-onda`), lida do token: o canvas não resolve `var()`. */
export function corDaOnda(forca: number): string {
  const cor = getComputedStyle(document.documentElement).getPropertyValue('--cc-onda').trim() || 'gray';
  return `color-mix(in oklab, ${cor} ${forca}%, transparent)`;
}
