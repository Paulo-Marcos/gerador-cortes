import { useState } from 'react';
import { DefinirSplitButton } from '@/features/editor/fase2/DefinirSplitButton';
import { cn } from '@/lib/utils';
import { useLayoutPresets } from '@/shared/palco/useLayoutPresets';
import { Icon, type IconName } from '@/upgrade/Icon';
import { palcoQueVale } from './leiturasDosPadroes';
import { AcaoDoPadrao } from './LinhaDoPadrao';
import { confirmarSemJanelaParaTodos, useDefinirPalcoAcima, type NivelAcima } from './palcoAcimaDoCorte';
import type { PalcoPadrao } from './shortsApi';
import { useEscolhaEmGravacao } from './trocarPadrao';

// RN-81: os dois degraus acima do corte, com o gesto da escada do layout horizontal
// (`EscopoLadder`): "Definir" usa o palco que está valendo aqui, a seta escolhe um preset, e a
// lixeira tira. Fica recolhido porque se define uma vez, e a linha do palco é de todo dia.

const DEGRAU: Record<NivelAcima, { titulo: string; icone: IconName; tirar: string }> = {
  live: { titulo: 'Live', icone: 'folder', tirar: 'Tirar o palco da live' },
  canal: { titulo: 'Canal (global)', icone: 'globe', tirar: 'Tirar o palco do canal' },
};

export function PalcoDaLiveEDoCanal({ corteId, palco }: { corteId: string; palco: PalcoPadrao }) {
  const [aberto, setAberto] = useState(false);
  if (palco.disponiveis.length === 0) return null;
  return (
    <div>
      <button
        type="button"
        aria-expanded={aberto}
        onClick={() => setAberto(!aberto)}
        className="inline-flex items-center gap-1 text-iris underline decoration-fg-3 underline-offset-2 hover:decoration-current focus-visible:ring-2 focus-visible:ring-foco"
      >
        definir para a live ou o canal
        <Icon name={aberto ? 'chevron-up' : 'chevron-down'} />
      </button>
      {aberto && (
        <div className="mt-1 space-y-1">
          <p className="text-fg-3">
            O corte vence a live, que vence o canal. Mudar aqui vale também para os outros cortes que não
            escolheram o palco deles.
          </p>
          <Degrau corteId={corteId} palco={palco} nivel="live" />
          <Degrau corteId={corteId} palco={palco} nivel="canal" />
        </div>
      )}
    </div>
  );
}

function Degrau({ corteId, palco, nivel }: { corteId: string; palco: PalcoPadrao; nivel: NivelAcima }) {
  const { titulo, icone, tirar } = DEGRAU[nivel];
  const presets = useLayoutPresets({ tipo: 'palco_short' }).data;
  const { gravacao, pronto } = useDefinirPalcoAcima(corteId, nivel);
  const gravando = useEscolhaEmGravacao(corteId, 'palco', nivel);
  const definido = gravando ?? (nivel === 'live' ? palco.da_live : palco.do_canal);
  const nome = palco.disponiveis.find((preset) => preset.id === definido)?.nome;
  const vale = palcoQueVale(palco);
  const ocupado = gravando !== undefined || !pronto;

  const definir = (id: string) => {
    if (confirmarSemJanelaParaTodos(presets?.find((preset) => preset.id === id), nivel)) gravacao.mutate(id);
  };
  const impedimento = !vale.id
    ? 'Nenhum palco vale neste corte: escolha um na seta ao lado.'
    : vale.id === definido
      ? 'Já é o palco que vale neste corte.'
      : undefined;

  return (
    <div
      role="group"
      aria-label={`Palco ${nivel === 'live' ? 'da live' : 'do canal'}`}
      className={cn(
        'flex flex-wrap items-center gap-x-2 gap-y-1 rounded-ladrilho border p-1.5',
        vale.origem === nivel ? 'border-iris-fio bg-iris-suave' : 'border-fio bg-vidro',
      )}
    >
      <Icon name={icone} className="flex-none text-fg-3" />
      <div className="min-w-0 flex-1">
        <span className="font-semibold text-fg">{titulo}</span>
        {vale.origem === nivel && <span className="ml-1.5 text-iris">em uso</span>}
        <div className="truncate" title={nome}>{nome ?? 'não definido'}</div>
      </div>
      <div className="flex flex-none items-center gap-1">
        <DefinirSplitButton
          label="Definir"
          presetTipo="palco_short"
          compact
          pending={ocupado}
          impedimento={impedimento}
          onOpenModal={() => definir(vale.id)}
          onApplyPreset={(preset) => definir(preset.id)}
        />
        {definido && (
          <AcaoDoPadrao
            icone={<Icon name="trash-2" />}
            nome={tirar}
            impedimento={ocupado ? 'Gravando…' : undefined}
            onClick={() => gravacao.mutate('')}
          />
        )}
      </div>
    </div>
  );
}
