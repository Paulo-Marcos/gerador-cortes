// RN-51: o que a tela mostra quando falta a capa. No envio avulso, o motivo da
// recusa e a saída; no lote, o interruptor que leva também os vídeos sem capa.
import { Button } from '@/components/ui/button';
import { Interruptor } from './pecasDoLote';
import { recusadoSemCapa } from './semCapa';

/** O recado de um envio que falhou. Se foi pela capa, traz o botão que publica assim mesmo. */
export function RecusaDoEnvio({
  erro,
  mensagem,
  className,
  onPublicarSemCapa,
}: {
  erro: unknown;
  mensagem: string;
  className: string;
  onPublicarSemCapa: () => void;
}) {
  return (
    <span className={className}>
      {mensagem}
      {recusadoSemCapa(erro) && (
        <Button type="button" variant="secundario" size="pq" className="ml-2" onClick={onPublicarSemCapa}>
          Publicar sem capa
        </Button>
      )}
    </span>
  );
}

/** O interruptor do lote. Quem o mostra confere antes se há rede que exige capa. */
export function SemCapaNoLote({
  ligado,
  onChange,
}: {
  ligado: boolean;
  onChange: (ligado: boolean) => void;
}) {
  return (
    <div className="rounded-ladrilho bg-poco p-2.5">
      <Interruptor
        name="sem_capa"
        ligado={ligado}
        onChange={onChange}
        titulo="Publicar sem capa"
        nota="desligado, o vídeo sem capa é pulado; ligado, ele sobe e a rede escolhe um quadro qualquer"
        alerta
      />
    </div>
  );
}
