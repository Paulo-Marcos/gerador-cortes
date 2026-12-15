import { NOME_DA_PREFERENCIA, PREFERENCIAS, useUpgradeTheme, type Preferencia } from '@/lib/tema';
import { Segmented } from '@/components/ui/segmented';
import { Switch } from '@/components/ui/switch';
import { Icon, type IconName } from './Icon';

// ─────────────────────────────────────────────────────────────────
// D-599 · O cartão "Aparência" das Configurações.
//
// O design reúne aqui os dois eixos da casca: TEMA (Ardósia, Névoa, Cinza 18% ou auto) e
// EFEITOS (desfoque na casca, ou superfícies sólidas). D-1137: com a barra superior
// fora (DIRECAO §7.0), este é o único lugar do tema; "Reduzir efeitos" tomou o
// lugar do antigo Vidro/Sólido e passou a tirar também a aurora.
// ─────────────────────────────────────────────────────────────────

const ICONE_DA_PREFERENCIA: Record<Preferencia, IconName> = {
  dark: 'moon',
  light: 'sun',
  cinza: 'contrast',
  auto: 'monitor',
};

const OPCOES_DE_TEMA = PREFERENCIAS.map((p) => ({
  valor: p,
  rotulo: (
    <>
      <Icon name={ICONE_DA_PREFERENCIA[p]} />
      {NOME_DA_PREFERENCIA[p]}
    </>
  ),
}));

export function AparenciaDaCasca() {
  const { preferencia, setTheme, glass, setGlass } = useUpgradeTheme();

  return (
    <div className="flex flex-col gap-2">
      <span className="font-mono text-micro font-bold tracking-[0.1em] text-fg-3">Aparência</span>
      <div className="flex flex-wrap items-center gap-3 rounded-cartao border border-fio bg-painel-solido p-[13px] shadow-topo">
        <span className="text-corpo font-semibold">Tema</span>
        <Segmented aria-label="Tema" value={preferencia} onValueChange={setTheme} opcoes={OPCOES_DE_TEMA} />

        <span className="h-[22px] w-px bg-fio-2" aria-hidden />

        {/* D-1137 (DIRECAO §3.6): a saída de emergência da GPU. Ligado, tira o
            desfoque da casca. Com os painéis opacos da D-1289, a tela não muda. É o `upgrade-glass`. */}
        <label className="flex items-center gap-2.5 text-corpo font-semibold text-fg">
          <Switch checked={!glass} onCheckedChange={(reduzir) => setGlass(!reduzir)} aria-describedby="reduzir-efeitos-ajuda" />
          Reduzir efeitos
        </label>
        <span id="reduzir-efeitos-ajuda" className="text-pequeno text-fg-3">
          {glass
            ? 'a casca ainda pede desfoque à placa de vídeo. Ligue para poupá-la: a tela fica igual'
            : 'sem desfoque em todas as telas: mais leve com vídeo e render'}
        </span>
      </div>
    </div>
  );
}
