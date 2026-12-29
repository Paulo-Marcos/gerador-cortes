import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { Segmented } from '@/components/ui/segmented';
import { mensagemErro } from '@/lib/mensagemErro';
import { cn } from '@/lib/utils';
import { rawEditorPath } from '@/features/post-production/postProductionNavigation';
import { Icon } from '@/upgrade/Icon';
import {
  avisosDaSincronia,
  dizerAntesDeLevar,
  dizerLevados,
  dizerSincronia,
  somarPasso,
  type AlvoDaSincronia,
  type SincroniaDoShort,
} from './sincroniaDoShort';
import { useFires } from './useFires';
import { useAjustarSincronia, useLevarSincronia, useSincroniaDoShort } from './useSincroniaDoShort';

const PASSOS = [
  { rotulo: 'Atrasar', passos: [-100, -20] },
  { rotulo: 'Adiantar', passos: [20, 100] },
];
const ALVOS = [
  { valor: 'webcam', rotulo: 'Só a webcam' },
  { valor: 'imagem', rotulo: 'Imagem toda' },
] as const;

type Gravar = (atraso_ms: number | null, alvo?: AlvoDaSincronia) => void;
type ParteDaFaixa = { sincronia: SincroniaDoShort; gravar: Gravar };

/**
 * RN-88: a boca no tempo da voz, neste short. Fechada é uma frase: o que o app fez e por quê.
 * Fica embaixo do player porque se acerta de ouvido, com o trecho tocando.
 */
export function SincroniaDoTrecho({ corteId, shortId }: { corteId: string; shortId: string }) {
  const { data, error } = useSincroniaDoShort(shortId);
  const ajustar = useAjustarSincronia(shortId);
  const levar = useLevarSincronia(shortId);
  const [aberta, setAberta] = useState(false);

  if (!data) {
    return error ? (
      <p className="text-micro text-aviso">
        Não consegui ler a sincronia deste short. {mensagemErro(error, 'O backend não respondeu.')}
      </p>
    ) : null;
  }

  const gravar: Gravar = (atraso_ms, alvo = data.alvo) => {
    levar.reset();
    ajustar.mutate({ atraso_ms, alvo });
  };
  const falha = ajustar.error ?? levar.error;

  return (
    <section
      aria-label="Sincronia da boca com a voz"
      className="flex flex-none flex-col gap-1.5 rounded-ladrilho border border-fio-2 bg-painel-solido px-3 py-2"
    >
      <div className="flex items-center gap-2">
        <p role="status" className="min-w-0 flex-1 text-pequeno leading-snug">
          {dizerSincronia(data)}
        </p>
        <Button
          variant="fantasma"
          size="pq"
          aria-expanded={aberta}
          onClick={() => setAberta((a) => !a)}
        >
          {aberta ? 'Fechar o ajuste' : 'Acertar à mão'}
        </Button>
      </div>

      <Avisos sincronia={data} gravar={gravar} />

      {aberta && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-fio pt-2">
          <Passos sincronia={data} gravar={gravar} />
          <Escolhas corteId={corteId} sincronia={data} gravar={gravar} />
          {data.modo !== 'automatico' && data.outros.mudam > 0 && (
            <div className="flex w-full flex-wrap items-center gap-2">
              <Button
                variant="fantasma"
                size="pq"
                disabled={ajustar.isPending || levar.isPending}
                onClick={() => levar.mutate()}
              >
                Usar nos outros shorts do corte
              </Button>
              <span className="text-micro text-fg-2">{dizerAntesDeLevar(data.outros)}</span>
            </div>
          )}
          {levar.data && (
            <p role="status" className="w-full text-micro text-fg-2">
              {dizerLevados(levar.data)}
            </p>
          )}
        </div>
      )}
      {falha && (
        <p className="text-micro text-aviso">
          Não gravou. {mensagemErro(falha, 'O backend não respondeu. Tente de novo.')}
        </p>
      )}
    </section>
  );
}

function Avisos({ sincronia, gravar }: ParteDaFaixa) {
  return avisosDaSincronia(sincronia).map((aviso) => (
    <div
      key={aviso.texto}
      className={cn(
        'flex items-center gap-2 text-micro',
        aviso.tom === 'aviso' ? 'text-aviso' : 'text-fg-2',
      )}
    >
      {aviso.tom === 'aviso' && <Icon name="triangle-alert" className="flex-none" />}
      <span className="min-w-0 flex-1">{aviso.texto}</span>
      {aviso.confere && (
        <Button variant="secundario" size="pq" onClick={() => gravar(sincronia.atraso_ms)}>
          Manter este ajuste
        </Button>
      )}
    </div>
  ));
}

function Passos({ sincronia, gravar }: ParteDaFaixa) {
  return PASSOS.map(({ rotulo, passos }) => (
    <div
      key={rotulo}
      role="group"
      aria-label={`${rotulo} a imagem`}
      className="flex items-center gap-1.5"
    >
      <span className="text-micro text-fg-2">{rotulo}</span>
      {passos.map((passo) => (
        <Button
          key={passo}
          variant="secundario"
          size="pq"
          aria-label={`${rotulo} a imagem ${Math.abs(passo)} ms`}
          disabled={somarPasso(sincronia, passo) === sincronia.atraso_ms}
          onClick={() => gravar(somarPasso(sincronia, passo))}
        >
          {`${passo > 0 ? '+' : '−'}${Math.abs(passo)} ms`}
        </Button>
      ))}
    </div>
  ));
}

function Escolhas({ corteId, sincronia, gravar }: ParteDaFaixa & { corteId: string }) {
  const fire = useFires().data?.fires.find((f) => f.corte_id === corteId);
  return (
    <>
      {sincronia.modo === 'manual' && (
        <Segmented
          aria-label="O que anda"
          value={sincronia.alvo}
          opcoes={ALVOS}
          onValueChange={(alvo) => gravar(sincronia.atraso_ms, alvo)}
        />
      )}
      <div className="flex flex-wrap items-center gap-1.5">
        {sincronia.modo !== 'automatico' && (
          <Button variant="fantasma" size="pq" onClick={() => gravar(null, 'webcam')}>
            Voltar ao automático
          </Button>
        )}
        {sincronia.modo !== 'como_esta' && (
          <Button variant="fantasma" size="pq" onClick={() => gravar(0, 'webcam')}>
            Deixar como está
          </Button>
        )}
        {fire && (
          <Button asChild variant="fantasma" size="pq">
            <Link to={rawEditorPath(fire.projeto_id, corteId)}>Acertar no corte</Link>
          </Button>
        )}
      </div>
    </>
  );
}
