import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ativoDe, motivoParaNaoEnviar, nomeDo, type CanalAVista } from '@/features/channels/canalVisto';
import { useCanais } from '@/features/channels/useChannels';
import { settingsApi } from '@/features/settings/api';
import { CHAVE_CONTAS_DOS_DESTINOS } from '@/features/settings/ContasDosDestinos';

/**
 * O canal em que o lote do YouTube vai sair: o ativo, o mesmo ponteiro de onde o envio tira o
 * login. A conta do YouTube é a gravada para ele, a única que o envio aceita (RN-31).
 */
export function useCanalDoEnvio(aberto: boolean) {
  const canais = useCanais();
  const contas = useQuery({
    queryKey: CHAVE_CONTAS_DOS_DESTINOS,
    queryFn: settingsApi.listarContasDosDestinos,
    enabled: aberto,
  });
  const { refetch: relerCanais } = canais;
  const { refetch: relerContas } = contas;
  // O canal que o operador teve à vista, e não o da última leitura: relida por trás, a lista
  // troca o nome na tela sem aviso, e o clique já a caminho sairia no canal novo.
  const [conferido, setConferido] = useState<CanalAVista>();
  // A lista pode ter sido lida bem antes, e o canal, trocado em outra aba.
  useEffect(() => {
    if (!aberto) return;
    let vigente = true;
    void relerCanais().then(({ isSuccess, data }) => {
      if (vigente && isSuccess) setConferido((antes) => (antes === undefined ? ativoDe(data) : antes));
    });
    void relerContas();
    return () => {
      vigente = false;
      setConferido(undefined);
    };
  }, [aberto, relerCanais, relerContas]);

  const canal = conferido === undefined ? undefined : canais.data?.canais.find((c) => c.ativo);
  return {
    canal,
    semCanal: conferido !== undefined && !canal,
    falhou: canais.isError,
    conta: contas.data?.find((c) => c.destino === 'youtube'),
    /** Relê o canal ativo; devolve o motivo de não enviar, ou nada. */
    conferir: async (): Promise<string | null> => {
      const lido = await relerCanais();
      if (lido.isError || !lido.data) return 'Não consegui confirmar o canal de destino. Nada foi enviado.';
      void relerContas();
      const agora = ativoDe(lido.data);
      setConferido(agora);
      return motivoParaNaoEnviar(conferido, agora);
    },
  };
}

export function DestinoDoLote({ destino }: { destino: Omit<ReturnType<typeof useCanalDoEnvio>, 'conferir'> }) {
  const { canal, semCanal, falhou, conta } = destino;
  if (!canal) {
    if (falhou) return <span className="block text-aviso">Não consegui ler o canal de destino.</span>;
    return <span className="block">{semCanal ? 'Nenhum canal ativo.' : 'Lendo o canal de destino…'}</span>;
  }
  return (
    <span className="block text-corpo text-fg">
      Canal de destino: <strong className="font-bold">{nomeDo(canal)}</strong>
      {canal.handle && ` (${canal.handle})`}
      {conta && (
        <span className="text-fg-2">
          {' · '}
          {conta.conta_id
            ? `conta do YouTube: ${conta.nome || conta.conta_id}`
            : 'o primeiro envio grava a conta do YouTube conectada'}
        </span>
      )}
    </span>
  );
}
