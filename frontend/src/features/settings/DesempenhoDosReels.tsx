// RN-87: o app lê as views dos Reels da conta, uma vez por dia. Aqui, ao lado da conta do
// Instagram, ele diz como está a leitura e, quando falta permissão, como autorizar. Sem
// token da API não há o que dizer, e nada aparece.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Button } from '@/components/ui/button';
import { settingsApi, type DesempenhoDosReels as Desempenho } from './api';
import { PassosDoTokenDoInstagram } from './PassosDoTokenDoInstagram';

export const CHAVE_DESEMPENHO_DOS_REELS = ['desempenho-dos-reels'];
const ENQUANTO_LE_MS = 3000;
const PEDEM_TOKEN_NOVO: Desempenho['situacao'][] = [
  'falta_permissao',
  'token_recusado',
  'conta_divergente',
];

/** O banco guarda UTC sem fuso; sem o "Z", o navegador leria como hora local. */
function dataLocal(utcSemFuso: string): string {
  return new Date(`${utcSemFuso}Z`).toLocaleString('pt-BR', {
    dateStyle: 'short',
    timeStyle: 'short',
  });
}

export function resumirLeitura({ medidos, aguardando, sem_medida }: Desempenho): string {
  if (medidos + aguardando + sem_medida === 0) return 'Nenhum Reel acompanhado ainda.';
  const partes = [
    `${medidos} com as views dos 7 primeiros dias`,
    `${aguardando} aguardando`,
    `${sem_medida} sem medida`,
  ];
  return `Reels acompanhados: ${partes.join(', ')}.`;
}

function Aviso({ desempenho }: { desempenho: Desempenho }) {
  const { situacao, mensagem, arquivo_do_token } = desempenho;
  const pedeToken = PEDEM_TOKEN_NOVO.includes(situacao);
  return (
    <>
      <p className="text-fg" data-pendencia={situacao}>
        {mensagem}
        {situacao === 'falta_permissao' && ' Publicar Reels continua funcionando.'}
      </p>
      {pedeToken && <PassosDoTokenDoInstagram arquivo={arquivo_do_token} />}
    </>
  );
}

export function DesempenhoDosReels() {
  const queryClient = useQueryClient();
  const { data } = useQuery({
    queryKey: CHAVE_DESEMPENHO_DOS_REELS,
    queryFn: settingsApi.obterDesempenhoDosReels,
    refetchInterval: (query) => (query.state.data?.lendo ? ENQUANTO_LE_MS : false),
  });
  const ler = useMutation({
    mutationFn: settingsApi.lerDesempenhoDosReels,
    onSuccess: (estado) => queryClient.setQueryData(CHAVE_DESEMPENHO_DOS_REELS, estado),
  });
  if (!data || data.situacao === 'sem_token') return null;

  const mostraResumo = !data.mensagem || data.ultima_leitura_em;
  const podeLer = data.situacao !== 'sem_conta' && data.situacao !== 'canal_trocado';
  return (
    <div className="grid gap-1.5 rounded-md border border-fio px-3 py-2 text-xs text-fg-2">
      {data.mensagem && <Aviso desempenho={data} />}
      {mostraResumo && <p>{resumirLeitura(data)}</p>}
      {mostraResumo && data.sem_medida > 0 && (
        <p>
          Sem medida é o Reel que o app não leu perto do 7º dia: ele fica fora da conta de horários.
        </p>
      )}
      {podeLer && (
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size="pq"
            variant="secundario"
            disabled={data.lendo || ler.isPending}
            onClick={() => ler.mutate()}
          >
            {data.lendo ? 'Lendo os Reels…' : 'Ler os Reels agora'}
          </Button>
          {data.ultima_leitura_em && (
            <span>Última leitura: {dataLocal(data.ultima_leitura_em)}</span>
          )}
        </div>
      )}
      {ler.isError && (
        <p role="alert" className="text-erro">
          Não consegui pedir a leitura. Confira se o app está aberto e tente de novo.
        </p>
      )}
    </div>
  );
}
