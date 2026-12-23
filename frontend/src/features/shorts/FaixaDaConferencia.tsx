// RN-56: a conferência da legenda de todos os prontos à vista, com o andamento e a lista
// de quem ficou fora do tempo. Os shorts que já existiam entram por aqui.
import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { mensagemErro } from '@/lib/mensagemErro';
import { faltaConferir, lerConferencia, placarDaConferencia } from './conferenciaDaLegenda';
import type { ShortPronto } from './shortsApi';
import { useConferencias, usePararConferencia, usePedirConferencia } from './useConferenciaDaLegenda';

export function FaixaDaConferencia({ prontos }: { prontos: ShortPronto[] }) {
  const { data } = useConferencias();
  const pedir = usePedirConferencia();
  const parar = usePararConferencia();
  // Sem resposta, cada cartão já diz que não conseguiu ler.
  if (!data || prontos.length === 0) return null;

  const conferencias = prontos.map((p) => data.shorts.find((s) => s.short_id === p.id));
  const faltam = faltaConferir(conferencias).map((i) => prontos[i].id);
  const fora = prontos
    .map((pronto, i) => ({ pronto, conferencia: conferencias[i] }))
    .filter(({ conferencia }) => conferencia?.situacao === 'fora');
  const erro = pedir.error ?? parar.error;

  return (
    <section
      aria-label="Conferência da legenda"
      className="mb-3 flex flex-col gap-1.5 rounded-cartao border border-fio-2 bg-painel-solido px-3 py-2"
    >
      <div className="flex flex-wrap items-center gap-2">
        <p className="min-w-0 flex-1 text-pequeno" role="status">
          {data.conferindo
            ? `Conferindo a legenda: ${data.feitos} de ${data.total}`
            : placarDaConferencia(conferencias)}
        </p>
        {faltam.length > 0 && (
          <Button size="pq" variant="secundario" disabled={pedir.isPending} onClick={() => pedir.mutate(faltam)}>
            {`Conferir ${faltam.length === 1 ? '1 legenda' : `${faltam.length} legendas`}`}
          </Button>
        )}
        {data.conferindo && (
          <Button size="pq" variant="fantasma" disabled={parar.isPending} onClick={() => parar.mutate()}>
            Parar a conferência
          </Button>
        )}
      </div>
      {fora.length > 0 && (
        <ul className="flex max-h-32 flex-col gap-0.5 overflow-y-auto text-micro">
          {fora.map(({ pronto, conferencia }) => (
            <li key={pronto.id} className="flex gap-1.5">
              <Link to={`/shorts/${pronto.corte_id}/workspace`} className="truncate text-iris hover:underline">
                {pronto.titulo || `Trecho ${pronto.numero}`}
              </Link>
              <span className="flex-none text-aviso">{lerConferencia(conferencia).selo}</span>
            </li>
          ))}
        </ul>
      )}
      {erro && <p className="text-micro text-aviso">{mensagemErro(erro, 'O backend não respondeu. Tente de novo.')}</p>}
    </section>
  );
}
