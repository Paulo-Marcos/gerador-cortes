// D-1168 (E-069 H-20; DIRECAO §7.6) · Uma linha por Fire: chama · capa 9:16 · título e live ·
// duração e bruto em mono · UM selo · contagem de shorts · "Abrir workspace" · ⋯.
//
// A linha nunca tem botão primário: a tela é de escolha. A ação de texto é uma só; o resto
// (editar a curadoria, finalizar, gerar) mora no ⋯. O título é o link da Curadoria — ele fica
// fora do ⋯ e do "Abrir workspace" porque um <a> dentro de outro não é HTML válido.
import { Link, useNavigate } from 'react-router-dom';
import { LinkDeAcao } from '@/components/ui/link-de-acao';
import { LinhaDaLista } from '@/components/ui/lista';
import { Miniatura } from '@/components/ui/miniatura';
import { OverflowMenu } from '@/components/ui/overflow-menu';
import { Selo } from '@/components/ui/selo';
import { resolveThumbUrl } from '@/lib/api';
import { urlDaMiniatura } from '@/lib/miniaturaDaCapa';
import { formatarDuracao } from '@/lib/utils';
import { Icon } from '@/upgrade/Icon';
import { VINDO_DA_LISTA } from '@/upgrade/voltarDaTela';
import { dicaDoWorkspace, itensDoMenuDoFire } from './acoesDoFire';
import { ContagemChips } from './ContagemChips';
import { RedesDoFire } from './RedesDoFire';
import { seloDoFire, type SeloDoFire } from './seloDoFire';
import { semDeOndeRecortar, useGerarShortsDoFire } from './GerarComIa';
import type { FireComBruto } from './shortsApi';
import { useMarcarFinalizado } from './useShortsDoCorte';

/** As colunas da lista, na ordem da linha. Uma só definição: o cabeçalho e a linha alinham. */
export const COLUNAS_DOS_FIRES = '20px 40px minmax(0,1fr) 124px 196px 112px 140px 32px';

/** D-1170: a capa em 64 px. A caixa tem 40 px e a lista, dezenas de linhas: a arte
 *  inteira (1080×1920) seria peso à toa. Sem capa, `undefined` = desenho vazio. */
function capaDaLinha(fire: FireComBruto): string | undefined {
  const arte = resolveThumbUrl(fire.projeto_id, fire.capa_path);
  if (!arte) return undefined;
  return urlDaMiniatura(arte) ?? arte;
}

interface SeloDaLinhaProps {
  selo: SeloDoFire;
  /** O nome do corte, para o leitor de tela saber qual linha ele finaliza. */
  corte: string;
  ocupado: boolean;
  aoFinalizar: () => void;
}

/**
 * O selo da linha. "Apto a finalizar" é o único que se aperta: faz o "Finalizar" do ⋯. A fita
 * sozinha não parece apertável (D-1289); o que diz "botão", parado, é o contorno do destaque,
 * o ícone do "Finalizar" e a fita reta.
 */
export function SeloDaLinha({ selo, corte, ocupado, aoFinalizar }: SeloDaLinhaProps) {
  if (!selo.finaliza) {
    return (
      <Selo tom={selo.tom} dica={selo.dica}>
        {selo.rotulo}
      </Selo>
    );
  }
  return (
    <button
      type="button"
      title={selo.dica}
      aria-label={`${selo.rotulo}: finalizar ${corte}`}
      disabled={ocupado}
      onClick={aoFinalizar}
      className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-pilula bg-vidro-2 shadow-feixe pl-1 pr-2 text-aviso transition-colors duration-150 hover:bg-vidro-3 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco disabled:cursor-wait disabled:opacity-60 motion-reduce:transition-none"
    >
      <Selo tom={selo.tom} className="![transform:none]">
        {selo.rotulo}
      </Selo>
      <Icon name="check-check" />
    </button>
  );
}

export function LinhaDoFire({ fire, liveRodando }: { fire: FireComBruto; liveRodando: boolean }) {
  const navegar = useNavigate();
  const marcar = useMarcarFinalizado();
  const { gerar, aviso } = useGerarShortsDoFire(fire);
  const selo = seloDoFire(fire);
  const finalizado = Boolean(fire.finalizado_em);

  const alternarFinalizado = () => marcar.mutate({ corteId: fire.corte_id, finalizado: !finalizado });

  const itens = itensDoMenuDoFire(fire, {
    editar: () => navegar(`/shorts/${fire.corte_id}`, { state: VINDO_DA_LISTA }),
    alternarFinalizado,
    gerar: () => gerar.mutate(),
    liveRodando,
    marcando: marcar.isPending,
    gerando: gerar.isPending,
  });

  return (
    <LinhaDaLista data-fire={fire.corte_id}>
      <span aria-hidden className="grid place-items-center text-fire">
        {fire.is_fire ? <Icon name="flame" size={16} /> : null}
      </span>
      <Miniatura src={capaDaLinha(fire)} proporcao="9/16" className="w-10" />
      <div className="min-w-0">
        <Link
          to={`/shorts/${fire.corte_id}`}
          state={VINDO_DA_LISTA}
          title={fire.titulo}
          className="block truncate rounded-etiqueta text-linha text-fg hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-foco"
        >
          {fire.titulo || `Corte ${fire.numero}`}
        </Link>
        <p className="truncate text-pequeno text-fg-3">
          {fire.projeto_titulo || 'live sem título'}
          {fire.tema_central ? ` · ${fire.tema_central}` : ''}
          {!fire.is_fire && fire.indicado ? ' · indicado' : ''}
        </p>
        {fire.shorts.total > 0 ? <RedesDoFire fire={fire} /> : null}
        {semDeOndeRecortar(fire) && !finalizado ? (
          <p className="text-micro text-aviso">Sem bruto e com a live limpa: use “Baixar a live e gerar” na faixa da live.</p>
        ) : null}
        {aviso ? <p className="text-micro text-fg-3">{aviso}</p> : null}
      </div>
      <p className="num m-0 flex flex-col text-fg-2">
        <span>{formatarDuracao(fire.duracao_seg)}</span>
        {/* D-502: sem bruto o corte aparece assim mesmo; dizer "0 MB" seria fingir um arquivo. */}
        <span className={fire.tem_bruto ? 'text-fg-3' : 'text-aviso'}>{fire.tem_bruto ? `${fire.bruto_mb} MB de bruto` : 'sem bruto'}</span>
      </p>
      <div>
        <SeloDaLinha selo={selo} corte={fire.titulo || `Corte ${fire.numero}`} ocupado={marcar.isPending} aoFinalizar={alternarFinalizado} />
      </div>
      <ContagemChips shorts={fire.shorts} />
      <LinkDeAcao asChild>
        <Link to={`/shorts/${fire.corte_id}/workspace`} state={VINDO_DA_LISTA} title={dicaDoWorkspace(fire)}>
          Abrir workspace
        </Link>
      </LinkDeAcao>
      <OverflowMenu items={itens} label={`Mais ações do corte ${fire.titulo || fire.numero}`} grande />
    </LinhaDaLista>
  );
}
