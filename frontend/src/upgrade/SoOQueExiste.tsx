import { Outlet, useNavigate, useParams } from 'react-router-dom';
import { EstadoDeErro } from '@/components/ui/estado-de-erro';
import { useCorte } from '@/features/editor/useCortes';
import { useProjeto } from '@/features/projeto-detalhe/useProjetoDetalhe';
import { naoExisteMais } from '@/shared/api';
import { useDefinirChrome } from './UpgradeChrome';

// O endereço de uma live ou de um Fire que não existe. As listas da API respondem vazio para um
// id desconhecido, e cada tela lia isso como "ainda não tem cortes". A pergunta "existe?" é da
// rota, então mora aqui uma vez, em volta de todas as telas da live e do Fire.
//
// Só o 404 responde "não existe". Com a API fora do ar ninguém sabe, e a falha é da tela.

/**
 * `failureReason` chega já na primeira recusa, antes de tentar de novo. Ele zera quando uma
 * releitura começa; aí vale o `error` da anterior, senão a tela antiga pisca até a resposta.
 */
const naoExiste = ({ failureReason, error }: { failureReason: unknown; error: unknown }) =>
  naoExisteMais(failureReason ?? error);

function NaoEncontrado({ titulo, motivo, acao, destino }: { titulo: string; motivo: string; acao: string; destino: string }) {
  const navigate = useNavigate();
  useDefinirChrome({ titulo, rotulos: [titulo] }, [titulo]);
  return <EstadoDeErro titulo={titulo} motivo={motivo} acao={acao} aoTentar={() => navigate(destino)} />;
}

export function SoLiveQueExiste() {
  const { id } = useParams<{ id: string }>();
  if (!naoExiste(useProjeto(id))) return <Outlet />;
  return (
    <NaoEncontrado
      titulo="Live não encontrada"
      motivo="O endereço não aponta para uma live deste canal. Ela pode ter sido removida ou ser de outro canal."
      acao="Ir para a Biblioteca"
      destino="/projetos"
    />
  );
}

export function SoFireQueExiste() {
  const { corteId } = useParams<{ corteId: string }>();
  if (!naoExiste(useCorte(corteId))) return <Outlet />;
  return (
    <NaoEncontrado
      titulo="Fire não encontrado"
      motivo="O endereço não aponta para um corte deste canal. Ele pode ter sido removido ou ser de outro canal."
      acao="Ir para Shorts"
      destino="/shorts"
    />
  );
}
