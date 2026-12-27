import { useLayoutPresets } from '@/shared/palco/useLayoutPresets';
import { Icon, ICONE_DO_CONCEITO } from '@/upgrade/Icon';
import { AcaoDoPadrao, AmostraDaCor, LinhaDoPadrao } from './LinhaDoPadrao';
import { resumoDaLegenda, SEM_TRECHO, type LegendaDoPreset } from './resumoDosPadroes';
import { DO_NIVEL, oEscolhidoNaLista, oQueFalta, palcoQueVale, usePalcoNaTela } from './leiturasDosPadroes';

/**
 * A legenda que os trechos herdam. Ela é do PALCO, e isso não se via: quem a procurava nos
 * padrões não achava nem o que valia nem onde mudar.
 */
export function LegendaDoPalcoPadrao({
  corteId,
  podeEditar,
  onEditarPalco,
}: {
  corteId: string;
  podeEditar: boolean;
  onEditarPalco: (presetId: string) => void;
}) {
  const { palco } = usePalcoNaTela(corteId);
  const presets = useLayoutPresets({ tipo: 'palco_short' });
  if (!palco) return null;

  const { id, origem } = palcoQueVale(palco);
  const escolhido = oEscolhidoNaLista(presets, id, palco.disponiveis);
  const preset = escolhido.data;
  const falta = escolhido.sumiu ? 'não consegui ler: o palco não existe mais' : id ? oQueFalta(escolhido) : null;
  const legenda = resumoDaLegenda(preset?.payload as LegendaDoPreset | undefined);
  const herdado = origem === 'live' || origem === 'canal' ? `, ${DO_NIVEL[origem]}` : '';
  const semPalco = id ? undefined : 'Escolha ou crie um palco antes: a legenda faz parte dele.';

  return (
    <LinhaDoPadrao
      icone="captions"
      rotulo="Legenda"
      escolha={
        <span className="min-w-0 flex-1 truncate text-micro text-fg" title={falta ?? legenda.texto}>
          {legenda.cor && <AmostraDaCor cor={legenda.cor} />}
          {falta ?? legenda.texto}
        </span>
      }
      acoes={
        <AcaoDoPadrao
          icone={<Icon name={ICONE_DO_CONCEITO.editar} />}
          nome="Editar a legenda padrão"
          impedimento={semPalco ?? (podeEditar ? undefined : SEM_TRECHO)}
          onClick={() => onEditarPalco(id)}
        />
      }
      origem={falta ? undefined : legenda.doPalco && preset ? `vem do palco “${preset.nome}”${herdado}` : 'a do canal'}
    />
  );
}
