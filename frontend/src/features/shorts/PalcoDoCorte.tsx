import { cn } from '@/lib/utils';
import type { EstadoPalco } from './shortsApi';
import { useEscolherPreset, usePalcoDoCorte } from './useShortsDoCorte';
import { Icon } from '@/upgrade/Icon';
import { mensagemErro } from '@/lib/mensagemErro';

// E-036/D-487: de onde saem as regiões que o palco recorta.
//
// Este painel existe por causa de um caso concreto: o corte que o operador
// renderizou está com `regioes: []`. Sem região, o palco usa o quadro inteiro —
// e o chrome verde da live volta, que é exatamente o que o palco veio evitar.
//
// Por isso o painel mostra a ORIGEM, não só o resultado. Um short torto precisa
// dizer por que está torto, senão o operador troca de arranjo achando que o
// problema é o modelo, quando é a falta de região.

const ROTULO_ORIGEM: Record<EstadoPalco['origem'], string> = {
  recorte_do_short: 'recorte deste short',
  preset_do_short: 'preset do short',
  preset: 'preset escolhido',
  layout_do_corte: 'posicionamento do corte',
  nenhuma: 'sem região marcada',
};

const ROTULO_REGIAO: Record<string, string> = {
  pessoa: 'pessoa',
  tela: 'tela compartilhada',
  quadro: 'quadro',
};

export function PalcoDoCorte({ corteId }: { corteId: string }) {
  const palco = usePalcoDoCorte(corteId);
  const escolher = useEscolherPreset(corteId);

  if (palco.isLoading) return null;

  if (palco.isError) {
    return (
      <p className="text-micro text-fg-3">
        Não consegui ler o palco: {mensagemErro(palco.error, 'erro desconhecido')}
      </p>
    );
  }

  const estado = palco.data;
  if (!estado) return null;

  const semRegiao = estado.origem === 'nenhuma';
  const regioes = Object.keys(estado.regioes);

  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
      {/* D-505: "recortes", e nao "palco".
          O seletor escolhe o PRESET DO CANAL, cujos nomes sao cenas do OBS
          ("Comp. 2 OBS", "FULL OBS") — nomes legitimos do horizontal, que sob o
          rotulo "palco" pareciam nomes de palco malfeitos. Eles nao nomeiam o
          palco: dizem de onde saem os recortes. O palco do short e o ARRANJO,
          que tem nomes proprios ("Tela em cima, pessoa embaixo"). */}
      <span className="inline-flex items-center gap-1 font-code text-micro text-fg-2">
        <Icon name="crop" />
        recortes
      </span>

      <select name="preset"
        aria-label="Preset do canal de onde saem os recortes"
        value={estado.presets_disponiveis.find((p) => p.nome === estado.preset)?.id ?? ''}
        disabled={escolher.isPending}
        onChange={(e) => escolher.mutate(e.target.value)}
        className="rounded-campo border border-transparent bg-poco px-1.5 py-1 text-micro text-fg outline-none focus-visible:ring-2 focus-visible:ring-foco focus:border-iris disabled:opacity-45"
      >
        <option value="">automático</option>
        {estado.presets_disponiveis.map((preset) => (
          <option key={preset.id} value={preset.id}>
            {preset.nome}
          </option>
        ))}
      </select>

      <span
        className={cn(
          'inline-flex items-center gap-1 font-code text-micro',
          semRegiao ? 'font-bold text-aviso' : 'text-fg-2',
        )}
        title={
          semRegiao
            ? 'Sem região, o palco usa o quadro inteiro — e a moldura da live entra junto no short.'
            : `Regiões: ${regioes.map((r) => ROTULO_REGIAO[r] ?? r).join(', ')}`
        }
      >
        {semRegiao && <Icon name="triangle-alert" />}
        {ROTULO_ORIGEM[estado.origem]}
        {!semRegiao && ` · ${regioes.map((r) => ROTULO_REGIAO[r] ?? r).join(' + ')}`}
      </span>

      {escolher.isError && (
        <span className="text-micro text-aviso">
          {mensagemErro(escolher.error, 'não consegui trocar')}
        </span>
      )}
    </div>
  );
}
