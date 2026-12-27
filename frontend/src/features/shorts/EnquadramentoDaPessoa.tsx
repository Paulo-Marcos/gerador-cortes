import { Button } from '@/components/ui/button';
import { useLayoutPresets } from '@/shared/palco/useLayoutPresets';
import type { PalcoShortPreset } from '@/types/presets';
import { Icon } from '@/upgrade/Icon';
import { palcoQueVale } from './leiturasDosPadroes';
import type { ShortSugerido } from './shortsApi';
import { usePalcoDoCorte, usePalcoPadrao } from './useShortsDoCorte';
import type { EnquadramentoEmUso } from './useTamanhoDoPalco';

/**
 * Sem o recorte próprio, o trecho ainda teria a pessoa de onde tirar?
 *
 * A mesma ordem de `palco_shorts.regioes_do_short`. Num corte nunca posicionado
 * a resposta é não, e "voltar" apagaria a única marcação e o palco com ela.
 */
function useTemPessoaHerdada(corteId: string, presetDeRecortes: string): boolean {
  const corte = usePalcoDoCorte(corteId).data;
  const padrao = palcoQueVale(usePalcoPadrao(corteId).data).id;
  const presets = useLayoutPresets({ tipo: 'palco_short' }).data;
  const doTrecho = corte?.presets_disponiveis.find((preset) => preset.id === presetDeRecortes);
  if (doTrecho) return doTrecho.regioes.includes('pessoa');
  const doPadrao = presets?.find((preset) => preset.id === padrao)?.payload as Partial<PalcoShortPreset> | undefined;
  return Boolean(doPadrao?.recortes?.pessoa) || 'pessoa' in (corte?.regioes ?? {});
}

/**
 * Quanto da live entra na janela da pessoa: rosto mais perto ou mais longe.
 *
 * Mexe no mesmo recorte que a seção 2 arrasta à mão, então o preset, a herança e
 * o render já o conhecem. No trecho que herda, o primeiro clique cria um recorte
 * só dele, e é isso que a frase avisa antes e depois.
 */
export function EnquadramentoDaPessoa({
  enquadramento,
  corteId,
  short,
  emPreset,
  ocupado,
}: {
  enquadramento: EnquadramentoEmUso | null;
  corteId: string;
  short: ShortSugerido;
  emPreset: boolean;
  ocupado: boolean;
}) {
  const temHerdado = useTemPessoaHerdada(corteId, short.palco_preset);
  if (!enquadramento) return null;
  const { medido, esperando, daLive, podeAproximar, podeAfastar, proprio, enquadrar, voltarAoHerdado } = enquadramento;
  const travado = ocupado || esperando || !medido;
  const espera = medido ? undefined : 'Espere o vídeo carregar: o recorte usa a resolução dele.';

  return (
    <div role="group" aria-label="Enquadramento da pessoa" className="mt-2 border-t border-fio pt-2">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="font-code text-micro text-fg-2">enquadramento</span>
        <Button
          size="pq"
          variant="secundario"
          title={espera}
          disabled={travado || !podeAproximar}
          onClick={() => enquadrar('mais perto')}
        >
          <Icon name="zoom-in" />
          mais perto
        </Button>
        <Button
          size="pq"
          variant="secundario"
          title={espera}
          disabled={travado || !podeAfastar}
          onClick={() => enquadrar('mais longe')}
        >
          <Icon name="zoom-out" />
          mais longe
        </Button>
        {medido && (
          <span className="font-code text-micro tabular-nums text-fg-2">
            {Math.round(daLive * 100)}% da largura da live
          </span>
        )}
        {proprio && temHerdado && !emPreset && (
          <Button size="pq" variant="fantasma" disabled={ocupado} onClick={voltarAoHerdado}>
            voltar ao enquadramento do corte
          </Button>
        )}
      </div>
      <p className="mt-1 text-micro text-fg-2">
        Quanto da live aparece dentro da janela; o tamanho dela não muda.{' '}
        {emPreset
          ? 'Vai junto no preset.'
          : proprio
            ? temHerdado
              ? 'Este trecho tem enquadramento próprio e não segue o do corte.'
              : 'Marcado só neste trecho: o corte não tem um enquadramento para ele seguir.'
            : 'Este trecho segue o do corte: mexer aqui cria um só para ele.'}
      </p>
    </div>
  );
}
