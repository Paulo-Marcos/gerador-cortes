import { useEffect, useMemo, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Modal } from '@/components/ui/modal';
import { useQueryClient } from '@tanstack/react-query';
import { exportStatusKey } from '@/features/projeto-detalhe/useProjetoDetalhe';
import type { StatusExportCorte } from '@/types/models';
import { publicacaoApi } from '@/features/publicacao/api';
import type { ModoDeQuando } from '@/features/shorts/agendaDoLote';
import { notasDeAgendamento } from '@/features/shorts/agendamentoDoLote';
import { QuandoDoLote } from '@/features/shorts/QuandoDoLote';
import { useQuandoDoLote } from '@/features/shorts/useQuandoDoLote';
import { Icon, ICONE_DO_CONCEITO } from '@/upgrade/Icon';
import { pedirGavetaDaFila } from '@/upgrade/useGavetaDaFila';
import { mensagemErro } from '@/lib/mensagemErro';
import { AvisoDoFinalAntigo } from './AvisoDoFinalAntigo';
import { DestinoDoLote, useCanalDoEnvio } from './canalDoEnvio';
import { CapaDoEnvio } from './CapaDoEnvio';
import { pedidoDoLoteYoutube } from './pedidoDoLoteYoutube';

// D-934: o lote do YouTube longo respeita a janela do público, como o de shorts.
//
// Antes, a agenda era local: um horário digitado e 15 minutos entre um corte e
// outro, sem blocos, sem teto por dia e sem olhar o que já estava agendado. Agora
// ela vem do backend — os blocos do destino `youtube` na tela de Canais, a partir
// do último corte já marcado — e aparece antes do clique, ajustável por linha.

interface Props {
  open: boolean;
  onClose: () => void;
  projetoId: string;
  cortesProntos: StatusExportCorte[];
}

// Fora do componente: a agenda é chaveada por eles, e um array novo a cada
// render pediria a agenda de novo.
const PLATAFORMAS = ['youtube'];
const NOTAS = notasDeAgendamento(PLATAFORMAS, { tiktokAssistido: false, instagramAssistido: false });
// Sem "agora": o lote do YouTube sempre agendou, e N vídeos públicos de uma vez
// é a cadência que a janela existe para evitar.
const MODOS: ModoDeQuando[] = ['uma_data', 'distribuir'];

export function PublicarMassaModal({ open, onClose, projetoId, cortesProntos }: Props) {
  const totalProntos = cortesProntos.length;
  const [quantidade, setQuantidade] = useState(totalProntos);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  // D-746: depois de enfileirar, o lote NÃO pode ser enviado de novo — um
  // segundo clique duplicava os vídeos no canal. O rodapé vira só "Fechar".
  const [loteEnviado, setLoteEnviado] = useState(false);
  const qc = useQueryClient();
  const { conferir, ...destino } = useCanalDoEnvio(open);

  useEffect(() => {
    if (!open) return;
    setQuantidade(totalProntos);
    setErro(null);
    setEnviando(false);
    setLoteEnviado(false);
  }, [open, totalProntos]);

  const escolhidos = useMemo(
    () => cortesProntos.slice(0, Math.max(0, Math.min(quantidade, totalProntos))),
    [cortesProntos, quantidade, totalProntos],
  );
  const alvos = useMemo(() => escolhidos.map((c) => `corte:${c.corte_id}`), [escolhidos]);
  const quando = useQuandoDoLote({
    alvos,
    plataformas: PLATAFORMAS,
    aberto: open,
    notas: NOTAS,
    modoInicial: 'distribuir',
  });
  const pedido = pedidoDoLoteYoutube(
    quando.modo,
    escolhidos.map((c) => c.corte_id),
    quando.linhas,
    quando.agendarPara,
  );
  const total = pedido.corte_ids.length;
  const rotuloDoAlvo = (alvoId: string) => {
    const corte = escolhidos.find((c) => c.corte_id === alvoId);
    return corte ? rotuloDoCorte(corte) : alvoId;
  };

  const capaDoAlvo = (alvoId: string) =>
    escolhidos.filter((c) => c.corte_id === alvoId).map((c) => <CapaDoEnvio key={c.corte_id} projetoId={projetoId} corte={c} />);

  const onPublicar = async () => {
    if (total === 0) return;
    setEnviando(true);
    setErro(null);
    // Publicar é público: se o canal mudou com a janela aberta, o operador confere antes.
    const motivo = await conferir();
    if (motivo) {
      setErro(motivo);
      setEnviando(false);
      return;
    }
    // Backend segura a fila; o navegador só dispara o lote.
    try {
      // Com as datas no pedido, o backend ignora o ritmo antigo (por dia e hora).
      await publicacaoApi.bulkYoutube(projetoId, { ...pedido, videos_por_dia: total, hora_publicacao: '00:00' });
      setLoteEnviado(true);
      void qc.invalidateQueries({ queryKey: exportStatusKey(projetoId) });
      // D-897: os uploads já são jobs da fila; o modal sai da frente e a gaveta mostra o andamento.
      onClose();
      pedirGavetaDaFila();
    } catch (err) {
      setErro(mensagemErro(err, 'erro desconhecido'));
    }
    setEnviando(false);
  };

  return (
    <Modal
      open={open} pendente={!loteEnviado && !enviando && (quantidade !== totalProntos || quando.mudou)}
      onClose={onClose}
      size="lg"
      title={
        <span className="flex items-center gap-2">
          <Icon name={ICONE_DO_CONCEITO.publicar} size={20} className="text-iris" /> Publicar em massa
        </span>
      }
      description={
        <>
          <DestinoDoLote destino={destino} />
          Cada corte cai num horário da janela do canal (tela de Canais), depois do último já agendado.
        </>
      }
      footer={
        <RodapeDoLote
          erro={erro}
          enviando={enviando}
          enviado={loteEnviado}
          cortes={escolhidos}
          total={total}
          pronto={quando.pronto}
          onClose={onClose}
          onPublicar={onPublicar}
        />
      }
    >
      {totalProntos === 0 ? (
        <div className="rounded-campo border border-fio-2 bg-painel-solido/60 p-4 text-center text-sm text-fg-3">
          Nenhum corte pronto para publicar no momento.
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          <QuantidadeDoLote
            valor={quantidade}
            maximo={totalProntos}
            desabilitada={enviando}
            onMudar={setQuantidade}
          />
          <QuandoDoLote {...quando.secao} modos={MODOS} rotuloDoAlvo={rotuloDoAlvo} capaDoAlvo={capaDoAlvo} />
          {/* Na agenda distribuída cada linha já traz a capa e o título; com uma data só, não há linhas. */}
          {quando.modo === 'uma_data' && <CortesDoLote projetoId={projetoId} cortes={escolhidos} />}
        </div>
      )}
    </Modal>
  );
}

const rotuloDoCorte = (corte: StatusExportCorte) => `#${corte.numero} ${corte.titulo_youtube || corte.titulo}`;

function QuantidadeDoLote({
  valor, maximo, desabilitada, onMudar,
}: {
  valor: number;
  maximo: number;
  desabilitada: boolean;
  onMudar: (valor: number) => void;
}) {
  return (
    <div className="flex w-1/2 flex-col gap-1.5">
      <Label htmlFor="qtd">Quantidade (máx. {maximo})</Label>
      <Input name="quantidade" inputMode="numeric"
        id="qtd"
        type="number"
        min={1}
        max={maximo}
        value={valor}
        onChange={(e) => onMudar(Math.max(1, Math.min(maximo, Number(e.target.value) || 1)))}
        disabled={desabilitada}
      />
    </div>
  );
}

function CortesDoLote({ projetoId, cortes }: { projetoId: string; cortes: StatusExportCorte[] }) {
  return (
    <ul className="space-y-1" aria-label="Cortes do lote">
      {cortes.map((c) => (
        <li key={c.corte_id} className="flex items-center gap-2 rounded-etiqueta bg-painel-solido px-2 py-1.5 text-pequeno">
          <CapaDoEnvio projetoId={projetoId} corte={c} />
          <span className="min-w-0 truncate" title={rotuloDoCorte(c)}>{rotuloDoCorte(c)}</span>
        </li>
      ))}
    </ul>
  );
}

/** Fora do miolo que rola: com muitos cortes, os avisos e os botões seguem à vista. */
function RodapeDoLote({
  erro, enviando, enviado, cortes, total, pronto, onClose, onPublicar,
}: {
  erro: string | null;
  enviando: boolean;
  enviado: boolean;
  cortes: StatusExportCorte[];
  total: number;
  pronto: boolean;
  onClose: () => void;
  onPublicar: () => void;
}) {
  return (
    <>
      <AvisoDoFinalAntigo cortes={cortes} className="basis-full" />
      {erro && (
        <p role="alert" className="flex basis-full items-center gap-1 text-pequeno text-erro">
          <Icon name="x-circle" className="shrink-0" /> {erro}
        </p>
      )}
      <Button type="button" variant={enviado ? 'secundario' : 'fantasma'} onClick={onClose} disabled={enviando}>
        {enviando ? 'Aguarde...' : 'Fechar'}
      </Button>
      {cortes.length > 0 && !enviado && (
        <Button variant="secundario" type="button" onClick={onPublicar} disabled={enviando || !pronto || total === 0}>
          {enviando ? <Icon name="loader-2" size={16} className="animate-spin" /> : <Icon name={ICONE_DO_CONCEITO.publicar} size={16} />}
          Publicar {total} {total === 1 ? 'corte' : 'cortes'}
        </Button>
      )}
    </>
  );
}
