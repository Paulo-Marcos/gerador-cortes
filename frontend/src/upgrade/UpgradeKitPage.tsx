import { useEffect, useState } from 'react';
import { Segmented } from '@/components/ui/segmented';
import { NOME_DA_PREFERENCIA, type Tema } from '@/lib/tema';
import { aplicarTemaNoDocumento } from './kit/KitEstado';
import { KitScreen } from './KitScreen';

// ─────────────────────────────────────────────────────────────────
// D-1132 (E-069 H-12) · a vitrine dos componentes, fora da casca.
//
// Rota própria e de nível superior (`/upgrade/kit`), sem passar pelo `App`: a casca antiga
// ainda existe e vestiria o kit com o material errado. O seletor de tema é um só, no
// cabeçalho (D-1135): põe o tema no <html>, onde moram os tokens `--cc-*`, e repõe na saída
// o que encontrou. Com um dono só, não há seção repondo o tema de outra.
// ─────────────────────────────────────────────────────────────────

export default function UpgradeKitPage() {
  const [tema, setTema] = useState<Tema>('dark');
  useEffect(() => aplicarTemaNoDocumento(document.documentElement, tema), [tema]);

  return (
    <div className="min-h-dvh bg-app px-4 py-6 font-sans text-fg sm:px-8">
      <header className="mx-auto mb-6 flex max-w-[1080px] flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-titulo">Componentes</h1>
          <p className="text-corpo text-fg-3">
            As peças que montam todas as telas, nos três temas.
          </p>
        </div>
        <Segmented
          aria-label="Tema do kit"
          value={tema}
          onValueChange={(v) => setTema(v as Tema)}
          opcoes={[
            { valor: 'dark', rotulo: NOME_DA_PREFERENCIA.dark },
            { valor: 'light', rotulo: NOME_DA_PREFERENCIA.light },
            { valor: 'cinza', rotulo: NOME_DA_PREFERENCIA.cinza },
          ]}
        />
      </header>
      <main className="mx-auto max-w-[1080px]">
        <KitScreen tema={tema} />
      </main>
    </div>
  );
}
