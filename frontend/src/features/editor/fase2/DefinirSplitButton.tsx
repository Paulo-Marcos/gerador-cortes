/**
 * Split button "Definir ▾" / "Mudar posicionamento ▾" (F-048).
 *
 * Botão principal abre o modal; chevron à direita abre dropdown com presets
 * de posicionamento — clicar em um preset aplica direto, sem abrir modal.
 */

import { Button } from '@/components/ui/button';
import { Menu, MenuContent, MenuItem, MenuRotulo, MenuSeparador, MenuTrigger } from '@/components/ui/menu';
import { cn } from '@/lib/utils';
import { useLayoutPresetsDoEstilo } from '@/features/channels/palcoDoEscopo';
import { temPalco } from '@/features/channels/usePalcoDoModal';
import type { LayoutPreset, LayoutPresetTipo } from '@/types/presets';
import { Icon } from '@/upgrade/Icon';
import type { LeituraDoPalco } from './PalcoDoPosicionamento';

interface DefinirSplitButtonProps {
  /** Texto do botão principal — "Definir", "Mudar posicionamento" etc. */
  label: string;
  /** Aberto ao clicar no botão principal. */
  onOpenModal: () => void;
  /** Aplicado ao clicar em um preset do dropdown. */
  onApplyPreset: (preset: LayoutPreset) => void;
  /** F-060: tipo de preset listado no dropdown (por modo). */
  presetTipo?: LayoutPresetTipo;
  /** Tom do botão (cor de destaque). */
  tone?: string;
  /** Por que o botão principal não serve agora: trava só ele e vira a dica. */
  impedimento?: string;
  /** O palco que o preset completa; ausente = aqui o preset não mexe no palco. */
  palco?: LeituraDoPalco;
  /** Pending durante mutation/save. */
  pending?: boolean;
  /** Compacto: usado em RegionItem. */
  compact?: boolean;
}

export function DefinirSplitButton({
  label,
  onOpenModal,
  onApplyPreset,
  presetTipo = 'posicionamento',
  impedimento,
  palco,
  pending,
  compact = false,
}: DefinirSplitButtonProps) {
  const { data: presets = [], isLoading } = useLayoutPresetsDoEstilo({ tipo: presetTipo });

  const esperaOPalco = (preset: LayoutPreset) =>
    Boolean(palco?.espera) && temPalco((preset.payload as { palco?: unknown } | null)?.palco);

  return (
    <div className="relative inline-flex">
      <Button
        type="button"
        variant="secundario"
        size="pq"
        onClick={onOpenModal}
        disabled={pending || Boolean(impedimento)}
        title={impedimento}
        className={cn('rounded-r-none border-r-0', compact && 'h-6 px-2 text-micro')}
      >
        {pending ? <Icon name="loader-2" className="animate-spin" /> : null}
        {label}
      </Button>
      {/* O menu do Radix cuida de abrir, fechar com Esc ou clique fora e devolver o foco. */}
      <Menu>
        <MenuTrigger asChild>
          <Button
            type="button"
            variant="secundario"
            size="pq"
            aria-label={`${label} — escolher preset`}
            className={cn('rounded-l-none px-1.5', compact && 'h-6')}
          >
            <Icon name="chevron-down" />
          </Button>
        </MenuTrigger>
        <MenuContent align="end" className="max-h-[260px] overflow-y-auto">
          <MenuRotulo>Aplicar preset</MenuRotulo>
          {isLoading ? (
            <div className="px-3 py-3 text-center text-pequeno text-fg-2">
              <Icon name="loader-2" className="inline animate-spin" /> Carregando…
            </div>
          ) : presets.length === 0 ? (
            <div className="px-3 py-3 text-center text-pequeno text-fg-2">
              Nenhum preset salvo.
              <br />
              <span className="text-micro">Crie no botão "Definir" → "Salvar como preset".</span>
            </div>
          ) : (
            presets.map((preset) => {
              const espera = esperaOPalco(preset) ? palco?.espera : undefined;
              return (
                <MenuItem key={preset.id} desligado={Boolean(espera)} title={espera} onSelect={() => onApplyPreset(preset)}>
                  <span className="truncate">{preset.nome}</span>
                </MenuItem>
              );
            })
          )}
          {palco?.ilegivel && presets.some(esperaOPalco) && (
            <>
              <MenuSeparador />
              <p role="alert" className="px-2.5 py-1 text-pequeno text-fg-2">Não consegui ler o palco.</p>
              {/* Item, e não botão solto: no menu, o teclado só chega aos itens. O menu fica aberto para o preset. */}
              <MenuItem
                icone="rotate-cw"
                onSelect={(evento) => {
                  evento.preventDefault();
                  palco.reler();
                }}
              >
                Tentar de novo
              </MenuItem>
            </>
          )}
        </MenuContent>
      </Menu>
    </div>
  );
}
