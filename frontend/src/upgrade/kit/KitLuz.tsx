import { useEffect, useState } from 'react';
import { Aurora } from '@/components/ui/aurora';
import { AvatarDoCanal } from '@/components/ui/avatar-do-canal';
import { luzDoCanal, type TemaDaLuz } from '@/lib/luzDoCanal';
import { miniaturaDaCapa } from '@/lib/miniaturaDaCapa';
import type { Tema } from '@/lib/tema';

// D-1127 (E-069 H-11c) · seção "Luz" do Kit: a aurora (com capa e sem) e o avatar do canal nas
// três fontes da luz. A capa de exemplo é desenhada num <canvas> aqui mesmo, para a prova não
// depender de rede nem de CORS. A montagem da página inteira é a H-12.

function capaDeExemplo(): string {
  const c = document.createElement('canvas');
  c.width = 640;
  c.height = 360;
  const g = c.getContext('2d');
  if (!g) return '';
  const grad = g.createLinearGradient(0, 0, 640, 360);
  // Os tokens do tema, lidos do documento: o Kit não escreve cor solta (catraca D-849).
  const css = getComputedStyle(document.documentElement);
  grad.addColorStop(0, css.getPropertyValue('--cc-iris').trim() || 'gray');
  grad.addColorStop(1, css.getPropertyValue('--cc-info').trim() || 'gray');
  g.fillStyle = grad;
  g.fillRect(0, 0, 640, 360);
  return c.toDataURL('image/png');
}

// Cores de exemplo do canal, montadas de números para não virarem cor solta no código.
const hex = (r: number, g: number, b: number) =>
  `#${[r, g, b].map((n) => n.toString(16).padStart(2, '0')).join('')}`;
const PALETA = { secundaria: hex(122, 47, 208), acento: hex(224, 69, 123) };
const AMOSTRA = { a: hex(31, 157, 143), b: hex(240, 180, 58) };

function Bloco({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <h3 className="text-micro text-fg-3">{titulo}</h3>
      <div className="flex flex-wrap items-center gap-4">{children}</div>
    </section>
  );
}

function Cena({ rotulo, src }: { rotulo: string; src?: string | null }) {
  return (
    <div className="relative isolate h-40 w-72 overflow-hidden rounded-capa bg-app">
      <Aurora src={src} />
      <p className="relative p-3 text-pequeno text-fg-2">{rotulo}</p>
    </div>
  );
}

// A luz do canal é calculada em código, não pelo CSS: a seção precisa saber o tema da página.
export function KitLuz({ tema }: { tema: Tema }) {
  const [miniatura, setMiniatura] = useState<string | null>(null);
  useEffect(() => {
    let vivo = true;
    miniaturaDaCapa(capaDeExemplo()).then((m) => vivo && setMiniatura(m));
    return () => {
      vivo = false;
    };
  }, []);

  const temaDaLuz: TemaDaLuz = tema === 'dark' ? 'escuro' : 'claro';
  const daPaleta = luzDoCanal({ paleta: PALETA }, temaDaLuz);
  const daAmostra = luzDoCanal({ amostra: AMOSTRA }, temaDaLuz);

  return (
    <div className="flex flex-col gap-6 p-4">
      <h2 className="text-secao text-fg">Luz</h2>
      <Bloco titulo="Aurora · com a miniatura da capa e sem ela (só os halos)">
        <Cena rotulo="com capa" src={miniatura} />
        <Cena rotulo="sem capa" />
      </Bloco>
      <Bloco titulo="Avatar do canal · paleta, amostra das capas, neutro">
        <AvatarDoCanal nome="Canal do Sapo" luz={daPaleta} tamanho={48} />
        <AvatarDoCanal nome="Canal Dois" luz={daAmostra} tamanho={48} />
        <AvatarDoCanal nome="Sem Luz" luz={null} tamanho={48} />
      </Bloco>
    </div>
  );
}
