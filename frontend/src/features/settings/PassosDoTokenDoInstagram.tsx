// RN-87: como trocar o token do Instagram por um que também leia estatísticas. O app nunca
// mostra nem pede o token na tela: ele vai do painel da Meta direto para o `.env`.
const PAINEL_DA_META = 'https://developers.facebook.com/apps/';

export function PassosDoTokenDoInstagram({ arquivo }: { arquivo: string }) {
  return (
    <details>
      <summary className="cursor-pointer font-semibold text-fg">Como autorizar</summary>
      <ol className="mt-1.5 grid list-decimal gap-1.5 pl-5">
        <li>
          Abra o{' '}
          <a
            href={PAINEL_DA_META}
            target="_blank"
            rel="noreferrer"
            className="font-medium text-iris underline-offset-2 hover:underline"
          >
            painel da Meta
          </a>{' '}
          e entre no app que publica os seus Reels.
        </li>
        <li>
          Em Instagram, na parte de permissões, deixe só as três que o app usa:{' '}
          <code>instagram_business_basic</code>, <code>instagram_business_content_publish</code> e{' '}
          <code>instagram_business_manage_insights</code>. Não adicione mensagens nem comentários.
        </li>
        <li>
          Na configuração da API com login do Instagram, gere um token novo para a conta deste canal
          e aceite essas três.
        </li>
        <li>
          No arquivo <code>backend/.env</code>, troque o valor de{' '}
          <code>INSTAGRAM_ACCESS_TOKEN</code> pelo novo. Não mande o token por mensagem: quem o tem
          publica na conta.
        </li>
        <li>
          Feche o app, apague o arquivo do token antigo, que valeria no lugar do novo, e esvazie a
          Lixeira: <code className="break-all">{arquivo}</code>
        </li>
        <li>Abra o app e clique em “Ler os Reels agora”.</li>
      </ol>
    </details>
  );
}
