import type { LeituraDoPlano } from './useTamanhoDoPalco';

/** No lugar da prévia do palco, enquanto o plano não chega: ele só vem depois de tudo gravado. */
export function SemPalcoAinda({ leitura }: { leitura?: LeituraDoPlano }) {
  return (
    <p role="status" className="text-pequeno text-fg-2">
      {leitura?.isError ? 'Não consegui ler o palco deste trecho.' : 'Montando o palco…'}
    </p>
  );
}
