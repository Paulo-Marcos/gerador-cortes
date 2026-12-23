// D-169 / RN-57: a conexão do YouTube no cartão do canal ATIVO. Conectado não é tudo ou
// nada: o login pode publicar e não ter a permissão de estatísticas. Esse estado diz o que
// funciona, o que não, e traz ali mesmo o botão que resolve.
import { Button } from '@/components/ui/button';
import { Selo } from '@/components/ui/selo';
import type { YoutubeAuthStatus } from '@/features/channels/api/canais';
import { Icon } from '@/upgrade/Icon';
import { ConectarYoutubeTutorial } from './ConectarYoutubeTutorial';

interface ConexaoDoYoutubeProps {
  youtube: YoutubeAuthStatus;
  busy: boolean;
  onConectar?: () => void;
  onDesconectar?: () => void;
  onChecar: () => void;
}

function Situacao({ youtube }: { youtube: YoutubeAuthStatus }) {
  if (youtube.fluxo_em_andamento) {
    return (
      <span className="text-corpo text-fg-2" role="status">
        <span className="inline-flex items-center gap-1.5">
          <Icon name="loader-2" className="animate-spin motion-reduce:animate-none" />
          Aguardando login no navegador…
        </span>
        <span className="block text-pequeno text-fg-3">
          Fechou a janela do Google? Em até 5 minutos o login expira e você tenta de novo.
        </span>
      </span>
    );
  }
  if (!youtube.conectado) {
    return <span className="text-corpo text-fg-2">YouTube desconectado</span>;
  }
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
      <span className="truncate text-corpo text-fg">
        YouTube conectado
        {youtube.canal_titulo && <span className="text-fg-2"> · {youtube.canal_titulo}</span>}
      </span>
      {youtube.sem_permissao_de_estatisticas && <Selo tom="convite">Sem estatísticas</Selo>}
    </div>
  );
}

function BotaoDeConectar({
  youtube,
  busy,
  onConectar,
}: Pick<ConexaoDoYoutubeProps, 'youtube' | 'busy' | 'onConectar'>) {
  const ocupado = busy || youtube.fluxo_em_andamento;
  return (
    <Button
      type="button"
      variant="secundario"
      size="pq"
      onClick={onConectar}
      disabled={ocupado || !youtube.cliente_configurado}
      title={
        youtube.cliente_configurado
          ? undefined
          : 'Falta o client_secrets.json: veja "Como conectar o YouTube" abaixo'
      }
    >
      {ocupado && <Icon name="loader-2" className="animate-spin motion-reduce:animate-none" />}
      {youtube.conectado ? 'Reconectar YouTube' : 'Conectar YouTube'}
    </Button>
  );
}

export function ConexaoDoYoutube({
  youtube,
  busy,
  onConectar,
  onDesconectar,
  onChecar,
}: ConexaoDoYoutubeProps) {
  const semEstatisticas = youtube.conectado && !!youtube.sem_permissao_de_estatisticas;
  const precisaDoTutorial = !youtube.conectado || (semEstatisticas && !youtube.cliente_configurado);
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-fio pt-3">
        <div className="flex min-w-0 items-center gap-2">
          <Icon name="youtube" size={16} className={youtube.conectado ? 'text-erro' : 'text-fg-3'} />
          <Situacao youtube={youtube} />
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {(semEstatisticas || !youtube.conectado) && (
            <BotaoDeConectar youtube={youtube} busy={busy} onConectar={onConectar} />
          )}
          {youtube.conectado && (
            <Button
              type="button"
              variant={semEstatisticas ? 'fantasma' : 'secundario'}
              size="pq"
              onClick={onDesconectar}
              disabled={busy || youtube.fluxo_em_andamento}
            >
              Desconectar
            </Button>
          )}
        </div>
      </div>

      {semEstatisticas && (
        <p className="text-pequeno text-fg-2" data-pendencia="estatisticas">
          <strong className="font-semibold text-fg">Publicar vídeos funciona.</strong> Views e
          retenção não atualizam: falta a permissão de estatísticas. Reconecte com a conta deste
          canal e, na tela do Google, deixe todas as permissões marcadas.
        </p>
      )}

      {precisaDoTutorial && (
        <ConectarYoutubeTutorial
          destino={youtube.client_secrets_destino}
          abertoDeInicio={!youtube.cliente_configurado}
          onChecarDeNovo={onChecar}
        />
      )}

      {youtube.erro && !youtube.fluxo_em_andamento && (
        <p role="alert" className="text-pequeno text-erro">
          O login não foi concluído. {youtube.erro}
          {youtube.conectado && ' A conexão que já existia continua valendo.'}
        </p>
      )}
    </>
  );
}
