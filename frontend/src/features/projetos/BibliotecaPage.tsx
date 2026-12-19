import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Card } from '@/components/ui/card';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { EstadoCarregando } from '@/components/ui/estado-vazio';
import { useToast } from '@/components/ui/toaster';
import { useCanais } from '@/features/channels/useChannels';
import { CanalNovo } from '@/features/projetos/CanalNovo';
import { ListaCompleta } from '@/features/projetos/ListaCompleta';
import { NovoProjetoForm } from '@/features/projetos/NovoProjetoForm';
import { cabecalhoDaBiblioteca, casaEsperaVoce, motivoDoErro } from '@/features/projetos/regrasDaBiblioteca';
import { useNomeDoOperador } from '@/features/projetos/useNomeDoOperador';
import { temFalhados, useProjetos, useReiniciarFalhados } from '@/features/projetos/useProjetos';
import type { Projeto } from '@/types/models';
import type { ScreenAction } from '@/upgrade/ScreenHeader';
import { useDefinirChrome } from '@/upgrade/UpgradeChrome';
import { mensagemErro } from '@/lib/mensagemErro';

// ─────────────────────────────────────────────────────────────────
// D-599 · A Biblioteca, primeira tela da casca. O cabeçalho é a saudação (o `h1` do
// `ScreenHeader`, com o primeiro nome do operador no feixe) e a frase do estado da
// casa (D-1148, DIRECAO §7.1). Abaixo, um dos quatro estados: carregando, erro, vazio
// (o canal novo) ou cheio — a grade de todas as lives (D-1282: a "sala" de entrada
// saiu; o operador só usava a grade).
//
// Esta função só junta dados e escolhe o estado; o que se vê está em
// `ConteudoDaBiblioteca`, que os testes renderizam sem rede.
// ─────────────────────────────────────────────────────────────────

export type EstadoDaBiblioteca =
  | { tipo: 'carregando' }
  | { tipo: 'erro'; motivo: string; tentar: () => void }
  | { tipo: 'vazio'; destino?: string; onBuscarLives: () => void; onLigarCanal: () => void }
  | { tipo: 'cheio'; projetos: Projeto[] };

/** O que a tela mostra em cada um dos quatro estados (DIRECAO §3.4). O status de
 *  sincronização mora no pé do trilho (D-1160), não aqui. */
export function ConteudoDaBiblioteca({ estado }: { estado: EstadoDaBiblioteca }): React.JSX.Element {
  switch (estado.tipo) {
    case 'carregando':
      return <EstadoCarregando frase="Buscando as lives…" linhas={3} />;
    case 'erro':
      return <EstadoDeErro titulo="Não deu para carregar as lives" motivo={estado.motivo} aoTentar={estado.tentar} />;
    case 'vazio':
      return <CanalNovo destino={estado.destino} onBuscarLives={estado.onBuscarLives} onLigarCanal={estado.onLigarCanal} />;
    case 'cheio':
      return <ListaCompleta projetos={estado.projetos} />;
  }
}

function useReiniciarFalhadosComAviso() {
  const reiniciar = useReiniciarFalhados();
  const { notify } = useToast();
  return () =>
    reiniciar.mutate(undefined, {
      onSuccess: (r) =>
        notify(
          r.total === 0 ? 'Nenhum projeto com falha de download para reiniciar.' : `${r.total} download(s) reiniciado(s).`,
          { tone: r.total === 0 ? 'info' : 'success' },
        ),
      onError: (err) => notify(mensagemErro(err, 'Erro ao reiniciar downloads.'), { tone: 'error' }),
    });
}

/** O canal ativo: o "@" para onde os cortes vão, quando ele está ligado ao YouTube. */
function useDestino(): string | undefined {
  const { data } = useCanais();
  const ativo = data?.canais.find((c) => c.id === data.ativo) ?? data?.canais.find((c) => c.ativo);
  return ativo?.youtube_channel_id && ativo.handle ? ativo.handle : undefined;
}

export default function BibliotecaPage() {
  const navigate = useNavigate();
  const [formAberto, setFormAberto] = useState(false);
  const { data, isLoading, isError, error, refetch } = useProjetos();
  const nome = useNomeDoOperador();
  const destino = useDestino();
  const reiniciarFalhados = useReiniciarFalhadosComAviso();

  const projetos = useMemo(() => data ?? [], [data]);
  const cabecalho = cabecalhoDaBiblioteca(new Date(), nome, data);
  const vazia = !isLoading && !isError && projetos.length === 0;

  const acoes: ScreenAction[] = [
    ...(temFalhados(projetos) ? [{ icone: 'rotate-ccw' as const, texto: 'Reiniciar falhados', onClick: reiniciarFalhados }] : []),
    ...(vazia ? [] : [{ icone: 'plus' as const, texto: 'Nova live', onClick: () => setFormAberto((a) => !a) }]),
  ];
  useDefinirChrome({ ...cabecalho, subEspera: casaEsperaVoce(data), acoes }, [
    cabecalho.titulo,
    cabecalho.sobretitulo,
    cabecalho.sub,
    acoes.length,
    vazia,
  ]);

  const estado: EstadoDaBiblioteca = isLoading
    ? { tipo: 'carregando' }
    : isError
      ? { tipo: 'erro', motivo: motivoDoErro(error), tentar: () => void refetch() }
      : vazia
        ? { tipo: 'vazio', destino, onBuscarLives: () => navigate('/buscar-lives'), onLigarCanal: () => navigate('/canais') }
        : { tipo: 'cheio', projetos };

  return (
    <div className="flex flex-col gap-6">
      {formAberto && !vazia && (
        <Card variante="vidro" className="p-4">
          <NovoProjetoForm onClose={() => setFormAberto(false)} />
        </Card>
      )}
      <ConteudoDaBiblioteca estado={estado} />
    </div>
  );
}
