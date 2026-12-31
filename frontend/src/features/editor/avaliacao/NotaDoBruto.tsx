import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { Modal } from '@/components/ui/modal';
import { rawEditorPath } from '@/features/post-production/postProductionNavigation';
import { Icon } from '@/upgrade/Icon';
import { AvaliacaoBrutoPanel } from './AvaliacaoBrutoPanel';
import { NotaEmEstrelas } from './NotaEmEstrelas';
import { useAvaliacaoBruto, useNotaACaminho } from './useAvaliacaoBruto';

// D-1344: a nota do bruto à vista, no Bruto e na Pós. Ela existia só na quarta aba da
// coluna do Bruto, e ninguém a achava. O clique abre os motivos, e cada motivo leva a
// dois lugares (RN-80): à Pós, para ouvir como ficou, e à tela de corte, para corrigir.

interface Props {
  projetoId: string;
  corteId: string;
  brutoPronto: boolean;
  /** Onde o corte começa na live, para o motivo dizer o tempo do relógio "No corte". */
  inicioSeg?: number;
  /** Já na tela de corte: leva o player ao ponto. Sem ele, abre a tela de corte. */
  onIrAoPonto?: (seg: number) => void;
}

function dicaDaNota(avaliando: boolean, doAnterior: boolean) {
  if (avaliando) return 'A nota do bruto novo está a caminho';
  if (doAnterior) return 'O bruto novo ainda não tem nota. Abra para reavaliar';
  return 'Ver os motivos da nota do bruto';
}

export function NotaDoBruto({ projetoId, corteId, brutoPronto, inicioSeg, onIrAoPonto }: Props) {
  const [aberto, setAberto] = useState(false);
  const navigate = useNavigate();
  const consulta = useAvaliacaoBruto(corteId);
  const avaliando = useNotaACaminho(corteId);
  const nota = consulta.data?.nota;
  const doAnterior = consulta.data?.do_bruto_atual === false;

  if (consulta.data === undefined || (!consulta.data && !brutoPronto)) return null;

  const irAoPonto = (seg: number) => {
    setAberto(false);
    if (onIrAoPonto) onIrAoPonto(seg);
    else navigate(rawEditorPath(projetoId, corteId, seg));
  };

  return (
    <>
      <Button
        type="button"
        variant="fantasma"
        size="pq"
        onClick={() => setAberto(true)}
        title={dicaDaNota(avaliando, doAnterior)}
      >
        {avaliando ? (
          <>
            <Icon name="loader" className="animate-spin motion-reduce:animate-none" />
            Avaliando…
          </>
        ) : nota ? (
          <>
            <NotaEmEstrelas nota={nota} />
            {doAnterior && 'do bruto anterior'}
          </>
        ) : (
          <>
            <Icon name="star" />
            Sem nota
          </>
        )}
      </Button>
      <Modal
        open={aberto}
        onClose={() => setAberto(false)}
        title="Nota do bruto"
        description="“Na Pós” toca como ficou, já sem os trechos removidos. “No corte” abre o ponto na tela de corte, para corrigir."
        footer={
          onIrAoPonto ? undefined : (
            <Button
              type="button"
              variant="secundario"
              onClick={() => navigate(rawEditorPath(projetoId, corteId))}
            >
              <Icon name="scissors" />
              Abrir a tela de corte
            </Button>
          )
        }
      >
        <AvaliacaoBrutoPanel
          corteId={corteId}
          inicioSeg={inicioSeg}
          onIrAoPonto={irAoPonto}
          onOuvirNaPos={() => setAberto(false)}
        />
      </Modal>
    </>
  );
}
