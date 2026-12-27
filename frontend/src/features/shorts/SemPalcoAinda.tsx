import { Button } from '@/components/ui/button';
import { DO_NIVEL, palcoQueVale } from './leiturasDosPadroes';
import { usePalcoPadrao } from './useShortsDoCorte';
import type { LeituraDoPlano } from './useTamanhoDoPalco';

/** No lugar da prévia do palco, enquanto o plano não chega: ele só vem depois de tudo gravado. */
export function SemPalcoAinda({ leitura }: { leitura?: LeituraDoPlano }) {
  return (
    <>
      <p role="status" className="text-pequeno text-fg-2">
        {leitura?.isError ? 'Não consegui ler o palco deste trecho.' : 'Montando o palco…'}
      </p>
      {leitura?.isError && leitura.refetch && (
        <Button type="button" variant="secundario" size="pq" onClick={() => void leitura.refetch?.()}>
          Tentar de novo
        </Button>
      )}
    </>
  );
}

/**
 * O plano chegou sem janela: sai o recorte 9:16, e a prévia ao lado some. Sem dizer, parece defeito.
 *
 * Com palco padrão, do corte ou herdado (RN-81), é nele que se marca: um conserto só, e todos os
 * trechos voltam. O editor avisa quando o preset é da live ou do canal.
 */
export function SemJanelaMarcada({
  corteId,
  onMarcar,
}: {
  corteId: string;
  onMarcar: (presetDoCorte: string | null) => void;
}) {
  const { id, nome, origem } = palcoQueVale(usePalcoPadrao(corteId).data);
  const padrao = nome && origem ? { id, nome, dono: DO_NIVEL[origem] } : null;
  return (
    <div className="flex w-[180px] flex-none flex-col items-start justify-center gap-2">
      <p role="status" className="text-pequeno text-fg-2">
        {padrao ? `O palco “${padrao.nome}” não tem janela marcada` : 'Nenhuma janela marcada neste trecho'}: sai só o
        recorte 9:16. Marque a pessoa ou a tela para ver o short montado aqui.
      </p>
      <Button type="button" variant="secundario" size="pq" onClick={() => onMarcar(padrao?.id ?? null)}>
        {padrao ? `Marcar no palco ${padrao.dono}` : 'Marcar neste trecho'}
      </Button>
    </div>
  );
}
