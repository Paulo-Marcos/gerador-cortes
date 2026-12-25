import { formatShortcut } from '@/shared/atalhos/shortcuts';
import { effectiveShortcutSpecs } from '@/shared/atalhos/shortcutsRegistry';
import { Icon } from '@/upgrade/Icon';
import { alternarModoFoco } from '@/upgrade/modoFoco';
import { FERRAMENTA_ICONE } from './salaDoEditor';

type TelaComFoco = 'bruto' | 'pos';

/** O que sobra na tela, além do player. */
const COM_O_PLAYER: Record<TelaComFoco, string> = { bruto: 'onda', pos: 'linha do tempo' };

/** O atalho em uso (com a reatribuição do usuário), para o `title`. */
function atalhoDoFoco(tela: TelaComFoco): string {
  const spec = effectiveShortcutSpecs().find((s) => s.id === `${tela}.modoFoco`);
  return spec ? formatShortcut(spec) : '';
}

/** D-1085 · Entra/sai do modo foco. `flutuante`: dentro do foco não sobra
 *  barra, então o botão de sair fica solto no canto, discreto. */
export function BotaoModoFoco({
  ativo,
  flutuante = false,
  tela = 'bruto',
}: {
  ativo: boolean;
  flutuante?: boolean;
  tela?: TelaComFoco;
}) {
  const rotulo = ativo ? 'Sair do modo foco' : `Modo foco: player e ${COM_O_PLAYER[tela]} em tela cheia`;
  return (
    <button
      type="button"
      aria-label={rotulo}
      aria-pressed={ativo}
      title={`${rotulo} (${atalhoDoFoco(tela)})`}
      onClick={alternarModoFoco}
      className={
        flutuante
          ? `absolute right-3 top-3 z-10 opacity-60 hover:opacity-100 focus-visible:opacity-100 ${FERRAMENTA_ICONE} bg-painel-solido`
          : FERRAMENTA_ICONE
      }
    >
      <Icon name={ativo ? 'minimize-2' : 'maximize-2'} />
    </button>
  );
}
