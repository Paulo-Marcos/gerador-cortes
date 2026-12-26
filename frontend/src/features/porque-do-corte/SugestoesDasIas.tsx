import type { ProviderIA } from '@/lib/providerIa';
import { formatarDuracao, formatarDuracaoHMS } from '@/lib/utils';
import type { Corte } from '@/types/models';

// RN-53 (issue 568): quando o corte do Claude e o do Gemini se sobrepõem, o app grava
// um só, do começo mais cedo ao fim mais tarde. Aqui o operador vê o que cada IA
// tinha sugerido, para julgar se o corte ficou longo demais. É só leitura: quem
// muda as bordas é o editor.

const NOME: Record<ProviderIA, string> = { claude: 'Claude', gemini: 'Gemini' };

type Sugestao = Corte['sugestoes_ia'][number];

const intervalo = (s: Sugestao) =>
  `${formatarDuracaoHMS(s.inicio_seg)} → ${formatarDuracaoHMS(s.fim_seg)}`;

/** Na lista de cortes: uma linha miúda sob o intervalo do corte juntado. */
export function SugestoesNaLinha({ sugestoes }: { sugestoes: Corte['sugestoes_ia'] | undefined }) {
  if (!sugestoes?.length) return null;
  return (
    <span className="flex min-w-0 flex-wrap gap-x-3 text-micro" title="O que cada IA sugeriu para este corte">
      {sugestoes.map((s) => (
        // Na coluna estreita o intervalo desce inteiro para baixo do nome da IA.
        <span key={s.modelo} className="flex flex-wrap gap-x-1">
          {NOME[s.modelo]} <span className="num text-micro">{intervalo(s)}</span>
        </span>
      ))}
    </span>
  );
}

/** No "Por que a IA escolheu": o intervalo, a duração e o título de cada uma. */
export function SugestoesDasIas({ sugestoes }: { sugestoes: Corte['sugestoes_ia'] | undefined }) {
  if (!sugestoes?.length) return null;
  return (
    <section className="flex flex-col gap-2">
      <span className="text-micro text-fg-2">O que cada IA sugeriu</span>
      <ul className="flex flex-col gap-2">
        {sugestoes.map((s) => (
          <li key={s.modelo} className="flex flex-col">
            <span className="text-corpo text-fg">
              {NOME[s.modelo]} · <span className="num">{intervalo(s)}</span>{' '}
              <span className="text-fg-2">({formatarDuracao(s.fim_seg - s.inicio_seg)})</span>
            </span>
            {s.titulo ? <span className="text-pequeno text-fg-2">{s.titulo}</span> : null}
          </li>
        ))}
      </ul>
      <span className="text-micro text-fg-3">
        As duas sugestões se sobrepunham e viraram este corte só.
      </span>
    </section>
  );
}
