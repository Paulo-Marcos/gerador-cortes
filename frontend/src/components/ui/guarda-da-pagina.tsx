import * as React from 'react';
import { UNSAFE_DataRouterContext, useBlocker, type Location } from 'react-router-dom';
import { ConfirmDialog } from '@/components/ui/confirm-dialog';
import { PEDIDO_DE_DESCARTE, ProvedorDaGuarda, useGuardaDeDescarte } from '@/components/ui/dialog';

// D-1205 (DIRECAO §8.2 Formulário): o formulário que mora direto na página não tem um
// `Dialog` para guardar a saída. A página é a guarda: os formulários declaram pelo mesmo
// `useAlteracaoPendente`, e a pergunta é a mesma da D-1197. Há três portas:
//   1. a que só troca o estado da tela (seção, aba): quem a abre passa por `pedirSaida`;
//   2. a que troca de rota: o `useBlocker` — UM por página, porque o roteador só atende
//      um de cada vez, e vários formulários dividem a mesma tela;
//   3. recarregar ou fechar a janela: o `beforeunload`, com o aviso do navegador.

/** De onde se está para onde se vai: esta mudança tira os formulários da tela? */
export type SaiDaTela = (atual: Location, proxima: Location) => boolean;

export function useGuardaDaPagina() {
  const guarda = useGuardaDeDescarte();
  // A saída já respondida na porta 1 pode gravar a URL: a porta 2 não pergunta de novo.
  const liberada = React.useRef(false);
  const { haPendencia, pedirSaida } = guarda;

  return {
    ...guarda,
    pedirSaida: (sair: () => void) =>
      pedirSaida(() => {
        liberada.current = true;
        try {
          sair();
        } finally {
          liberada.current = false;
        }
      }),
    barraARota: () => !liberada.current && haPendencia(),
  };
}

type GuardaDaPaginaViva = ReturnType<typeof useGuardaDaPagina>;

export function GuardaDaPagina({
  guarda,
  saiDaTela,
  children,
}: {
  guarda: GuardaDaPaginaViva;
  saiDaTela: SaiDaTela;
  children: React.ReactNode;
}) {
  // O `useBlocker` só existe no roteador de dados; fora dele não há rota para barrar.
  const temRoteadorDeDados = React.useContext(UNSAFE_DataRouterContext) !== null;
  useAvisoAoSairDaJanela(guarda.haPendencia);

  return (
    <>
      <ProvedorDaGuarda value={guarda.declarar}>{children}</ProvedorDaGuarda>
      {temRoteadorDeDados && (
        <BloqueioDeRota deveBarrar={(atual, proxima) => saiDaTela(atual, proxima) && guarda.barraARota()} />
      )}
      {guarda.confirmacao}
    </>
  );
}

function BloqueioDeRota({ deveBarrar }: { deveBarrar: SaiDaTela }) {
  const bloqueio = useBlocker(({ currentLocation, nextLocation }) => deveBarrar(currentLocation, nextLocation));
  if (bloqueio.state !== 'blocked') return null;
  return <ConfirmDialog pedido={PEDIDO_DE_DESCARTE} onCancel={() => bloqueio.reset()} onConfirm={() => bloqueio.proceed()} />;
}

function useAvisoAoSairDaJanela(haPendencia: () => boolean) {
  React.useEffect(() => {
    const avisar = (evento: BeforeUnloadEvent) => {
      if (!haPendencia()) return;
      evento.preventDefault();
      evento.returnValue = '';
    };
    window.addEventListener('beforeunload', avisar);
    return () => window.removeEventListener('beforeunload', avisar);
  });
}
