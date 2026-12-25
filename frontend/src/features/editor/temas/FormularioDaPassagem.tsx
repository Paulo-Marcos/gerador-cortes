import type { FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import { Chip } from '@/components/ui/chip';
import { Field } from '@/components/ui/field';
import { Input } from '@/components/ui/input';
import { Segmented } from '@/components/ui/segmented';
import { Textarea } from '@/components/ui/textarea';
import type { Corte } from '@/types/models';
import type { GuardarPassagemRequest } from '../api/temas';
import { CamposDoIntervalo } from '../fase1/CamposDoIntervalo';
import {
  acharTema,
  intervaloDoCorte,
  motivoDoIntervaloInvalido,
  pedidoDeGuardar,
  rotuloDeGuardar,
  sugerirTemas,
  type AlcanceDaPassagem,
  type IntervaloHms,
} from './regrasDaPassagem';

const ALCANCES = [
  { valor: 'corte', rotulo: 'O corte inteiro' },
  { valor: 'intervalo', rotulo: 'Um intervalo' },
] as const;

/** O que o operador escreveu e ainda não guardou. Mora fora do painel, que desmonta ao fechar. */
export interface RascunhoDaPassagem {
  alcance: AlcanceDaPassagem;
  /** O intervalo marcado; `null` enquanto ninguém mexeu, e aí vale o do corte. */
  marcado: IntervaloHms | null;
  tema: string;
  anotacao: string;
}

export const RASCUNHO_VAZIO: RascunhoDaPassagem = { alcance: 'corte', marcado: null, tema: '', anotacao: '' };

interface FormularioDaPassagemProps {
  corte: Pick<Corte, 'inicio_seg' | 'fim_seg' | 'desvios'>;
  currentTime: number;
  temas: { id: string; nome: string }[];
  guardando: boolean;
  rascunho: RascunhoDaPassagem;
  onRascunho: (mudanca: Partial<RascunhoDaPassagem>) => void;
  onGuardar: (passagem: GuardarPassagemRequest) => void;
}

export function FormularioDaPassagem({
  corte,
  currentTime,
  temas,
  guardando,
  rascunho,
  onRascunho,
  onGuardar,
}: FormularioDaPassagemProps) {
  const { alcance, tema, anotacao } = rascunho;
  const doCorte = intervaloDoCorte(corte);
  const marcado = rascunho.marcado ?? doCorte;

  const intervalo = alcance === 'corte' ? doCorte : marcado;
  const invalido = motivoDoIntervaloInvalido(intervalo);
  const pedido = pedidoDeGuardar({ intervalo, tema, anotacao });
  const escolhido = acharTema(temas, tema);

  function guardar(e: FormEvent) {
    e.preventDefault();
    if (guardando || !pedido) return;
    onGuardar(pedido);
  }

  return (
    <form onSubmit={guardar} className="flex flex-col gap-3">
      <Segmented aria-label="O que guardar" cheio value={alcance} onValueChange={(novo) => onRascunho({ alcance: novo })} opcoes={ALCANCES} />
      {alcance === 'corte' ? (
        <p className="text-micro text-fg-3">
          <span className="font-mono tabular-nums text-fg-2">{doCorte.inicio} → {doCorte.fim}</span> da live
          {corte.desvios?.length ? ', com os trechos que você tirou do corte.' : '.'}
        </p>
      ) : (
        <div>
          <div className="flex items-center justify-between gap-1">
            <CamposDoIntervalo
              inicio={marcado.inicio}
              fim={marcado.fim}
              currentTime={currentTime}
              onInicio={(inicio) => onRascunho({ marcado: { ...marcado, inicio } })}
              onFim={(fim) => onRascunho({ marcado: { ...marcado, fim } })}
            />
          </div>
          <p className="mt-1.5 text-micro text-fg-3">
            {invalido ? <span role="alert" className="text-erro">{invalido}</span> : 'O relógio marca o ponto em que o vídeo está.'}
          </p>
        </div>
      )}
      <Field rotulo="Tema">
        <Input
          name="tema"
          value={tema}
          maxLength={80}
          placeholder={temas.length > 0 ? 'Escolha abaixo ou escreva um novo' : 'Escreva o nome do primeiro tema'}
          onChange={(e) => onRascunho({ tema: e.target.value })}
        />
      </Field>
      {temas.length > 0 ? (
        <div role="group" aria-label="Temas do canal" className="-mt-1 flex max-h-[68px] flex-wrap gap-1.5 overflow-y-auto">
          {sugerirTemas(temas, tema).map((t) => (
            <Chip key={t.id} pressionado={t === escolhido} onClick={() => onRascunho({ tema: t.nome })} className="max-w-full">
              <span className="truncate leading-normal">{t.nome}</span>
            </Chip>
          ))}
        </div>
      ) : null}
      <Field rotulo="Anotação (opcional)">
        <Textarea
          name="anotacao"
          value={anotacao}
          placeholder="Por que vale guardar?"
          className="min-h-[60px]"
          onChange={(e) => onRascunho({ anotacao: e.target.value })}
        />
      </Field>
      <Button type="submit" variant="secundario" disabled={!pedido} carregando={guardando}>
        <span className="truncate leading-normal">{rotuloDeGuardar(temas, tema)}</span>
      </Button>
    </form>
  );
}
