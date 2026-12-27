import { useEffect, useMemo, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { useAlteracaoPendente } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { exportStatusKey } from '@/shared/chavesDeCache';
import { PainelDoLote } from '@/features/shorts/PainelDoLote';
import { paraEnvio } from '@/features/shorts/agendaDoLote';
import { notasDeAgendamento } from '@/features/shorts/agendamentoDoLote';
import { CanalDeDestino } from '@/features/channels/CanalDeDestino';
import type { DestinoVisto } from '@/features/channels/canalVisto';
import { QuandoDoLote } from '@/features/shorts/QuandoDoLote';
import { useQuandoDoLote } from '@/features/shorts/useQuandoDoLote';
import { motivoDoErro, type EnvioAssistido } from '@/features/shorts/shortsApi';
import { SemCapaNoLote } from '@/features/shorts/RecusaDoEnvio';
import { useCancelarLote, useCriarLote, useLoteAtual } from '@/features/shorts/useLotePublicacao';
import type { StatusExportCorte } from '@/types/models';
import { AvisoDaCapaDeOutroVideo } from './AvisoDaCapaDeOutroVideo';
import { AvisoDoFinalAntigo } from './AvisoDoFinalAntigo';
import { alvosDoLoteNoTiktok } from './listasDePublicacao';
import { recadoDosPulados, usePreparoDosPacotes } from './usePreparoDosPacotes';
import { Icon } from '@/upgrade/Icon';

// D-799: o "subir todos" dos cortes no TikTok.
//
// ## O robô em lote, e não um botão por linha
//
// O operador clicava "Assistido" em cada corte e ficava de babá: um upload por
// vez, olhando o Chrome para ele não travar. Agora o lote do backend (o mesmo
// dos shorts, D-564) sobe todos em sequência, com o Chrome fora da tela, sem
// esperar a publicação de um para começar o próximo. No fim a janela volta, com
// uma aba pronta por corte, e ele só passa clicando Publicar.
//
// Com "publicar sozinho", nem isso — e mesmo assim o robô não publica um corte
// cuja capa não entrou (RN-26): esse fica esperando, com o motivo na linha.
//
// ## O "Preparar pacotes" continua ao lado
//
// Ele não depende da página do TikTok. No dia em que o Studio redesenhar e o
// robô quebrar, é o caminho que segue funcionando.
//
// ## Quando (D-934)
//
// O lote distribui pela janela do canal, no destino `tiktok_horizontal`: a conta
// é a dos shorts, mas a fila e o ritmo são outros (RN-29) — o horizontal parte
// do último horizontal já marcado. "Uma data" e "agora" seguem ao lado.

const PLATAFORMA = 'tiktok_horizontal';
const PLATAFORMAS = [PLATAFORMA];
const NOTAS = notasDeAgendamento(PLATAFORMAS, { tiktokAssistido: true, instagramAssistido: false });

interface Props {
  projetoId: string;
  pendentes: StatusExportCorte[];
  /** D-834: o "publicar sozinho" vem do modal; a data do lote, do Quando dele (D-934). */
  envio: EnvioAssistido;
  /** RN-31: o canal que o modal mostra, conferido no clique. */
  destino?: DestinoVisto;
  onPreparado: (corteId: string) => void;
  /** D-897: o lote começou — quem abriu o modal fecha e leva o operador à gaveta da fila. */
  onDisparado?: () => void;
}

export function LoteDoTiktokHorizontal({ projetoId, pendentes, envio, destino, onPreparado, onDisparado }: Props) {
  const [quantidade, setQuantidade] = useState(0);
  const [semCapa, setSemCapa] = useState(false);
  const alvos = alvosDoLoteNoTiktok(pendentes, quantidade);

  const subir = useCriarLote();
  const cancelar = useCancelarLote();
  const raia = useRaiaDoTiktokHorizontal(projetoId);
  const correndo = Boolean(raia && !raia.terminou);
  const quando = useQuandoDoLote({
    alvos,
    plataformas: PLATAFORMAS,
    aberto: true,
    notas: NOTAS,
    modoInicial: 'distribuir',
  });
  useAlteracaoPendente(quantidade !== 0 || semCapa || quando.mudou);
  const rotuloDoAlvo = (alvoId: string) => {
    const corte = pendentes.find((c) => c.corte_id === alvoId);
    return corte ? `#${corte.numero} ${corte.titulo}` : alvoId;
  };

  const preparar = usePreparoDosPacotes(onPreparado);

  function subirTodos() {
    subir.mutate({
      alvos,
      plataformas: [PLATAFORMA],
      opcoes: {
        tiktokAssistido: true,
        instagramAssistido: false,
        ...envio,
        agendarPara: quando.agendarPara,
        agenda: quando.modo === 'distribuir' ? paraEnvio(quando.linhas) : undefined,
        republicar: false,
        semCapa,
      },
      destino,
    }, { onSuccess: onDisparado });
  }

  return (
    <div className="space-y-2 rounded-ladrilho border border-fio-2 bg-painel-solido px-2.5 py-2">
      {destino && <CanalDeDestino canal={destino.canal} />}
      <AvisoDoFinalAntigo cortes={pendentes.slice(0, alvos.length)} />
      <AvisoDaCapaDeOutroVideo cortes={pendentes.slice(0, alvos.length)} />
      <QuandoDoLote {...quando.secao} rotuloDoAlvo={rotuloDoAlvo} />
      <SemCapaNoLote ligado={semCapa} onChange={setSemCapa} />
      <div className="flex flex-wrap items-center gap-2">
        <CampoQuantos total={pendentes.length} valor={quantidade} onChange={setQuantidade} />
        <Button variant="secundario"
          size="pq"
          disabled={subir.isPending || correndo || alvos.length === 0 || !quando.pronto}
          onClick={subirTodos}
          title="O robô sobe um por um no navegador dele, fora da tela, com legenda e capa. No fim a janela volta com as abas prontas."
        >
          {subir.isPending || correndo ? <Icon name="loader-2" className="animate-spin" /> : <Icon name="bot" />}
          {correndo ? 'subindo…' : `Subir todos (${alvos.length})`}
        </Button>
        <Button
          variant="secundario"
          size="pq"
          disabled={preparar.isPending || alvos.length === 0}
          onClick={() => preparar.mutate({ cortes: pendentes.slice(0, alvos.length), semCapa })}
          title="Só monta as pastas, sem abrir nada. Caminho de reserva se o robô quebrar."
        >
          {preparar.isPending ? <Icon name="loader-2" className="animate-spin" /> : <Icon name="package" />}
          {preparar.isPending ? 'montando…' : 'Só preparar pacotes'}
        </Button>
        {correndo && (
          <Button
            variant="fantasma"
            size="pq"
            disabled={cancelar.isPending}
            onClick={() => cancelar.mutate()}
          >
            <Icon name="x-circle" />
            Cancelar
          </Button>
        )}
      </div>

      {(subir.isError || preparar.isError) && (
        <p className="text-micro text-aviso">
          {motivoDoErro(subir.error ?? preparar.error, 'não consegui começar o lote')}
        </p>
      )}

      {Boolean(preparar.data?.length) && (
        <p className="text-micro text-aviso">{recadoDosPulados(preparar.data ?? [])}</p>
      )}

      {raia && <PainelDoLote raias={[raia]} />}
    </div>
  );
}

/** Quantos cortes o lote leva. Vazio quer dizer todos — o caso comum. */
function CampoQuantos({
  total,
  valor,
  onChange,
}: {
  total: number;
  valor: number;
  onChange: (valor: number) => void;
}) {
  return (
    <label className="flex items-center gap-1.5 text-pequeno">
      Quantos
      <Input name="quantidade" inputMode="numeric"
        type="number"
        min={1}
        max={total}
        value={valor || ''}
        placeholder={String(total)}
        onChange={(e) => onChange(Number(e.target.value) || 0)}
        className="h-7 w-[68px] text-center text-pequeno"
        aria-label="Quantos cortes subir"
      />
      de {total}
    </label>
  );
}

/**
 * A raia do TikTok horizontal no lote atual, se houver — e a tela do projeto
 * atualizada conforme os cortes vão sendo publicados.
 */
function useRaiaDoTiktokHorizontal(projetoId: string) {
  const { data } = useLoteAtual();
  const lote = data?.lote;
  const raia = useMemo(
    () => lote?.raias.find((r) => r.plataforma === PLATAFORMA),
    [lote],
  );
  const publicados = raia?.itens.filter((i) => i.estado === 'publicado').length ?? 0;

  const cliente = useQueryClient();
  useEffect(() => {
    // A linha de cada corte lê `tiktok_publicado_em` do status de exportação;
    // sem isto ela seguiria "pendente" com o corte já no ar.
    if (publicados > 0) void cliente.invalidateQueries({ queryKey: exportStatusKey(projetoId) });
  }, [publicados, cliente, projetoId]);

  return raia ? { ...raia, terminou: Boolean(lote?.terminou) } : undefined;
}
