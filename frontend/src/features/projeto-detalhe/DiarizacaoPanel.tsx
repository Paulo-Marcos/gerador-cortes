// D-286 (Phase C) — painel de diarização de falantes na Análise IA.
//
// Fica dentro do bloco "AI" do AnaliseIaModal. Oferece: (1) o toggle de usar a
// diarização no prompt, (2) rodar a diarização sob demanda, e (3) rebatizar os
// falantes (nome + quem é o canal) antes de gerar os cortes.
import { useEffect, useMemo, useState } from 'react';
import { Button } from '@/components/ui/button';
import { useAlteracaoPendente } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import type { FalantesMap } from '@/features/diarizacao/api';
import {
  useAtualizarFalantes,
  useDiarizarProjeto,
  useFalantes,
} from '@/features/diarizacao/useDiarizacao';
import { Icon } from '@/upgrade/Icon';

interface Props {
  projetoId: string;
  enabled: boolean;
  usarDiarizacao: boolean;
  onToggleUsar: (value: boolean) => void;
}

export function DiarizacaoPanel({ projetoId, enabled, usarDiarizacao, onToggleUsar }: Props) {
  const falantesQuery = useFalantes(projetoId, enabled);
  const diarizar = useDiarizarProjeto(projetoId);
  const salvar = useAtualizarFalantes(projetoId);

  const [rascunho, setRascunho] = useState<FalantesMap>({});

  // Sincroniza o rascunho editável quando o mapa persistido carrega/muda.
  useEffect(() => {
    if (falantesQuery.data?.falantes) setRascunho(falantesQuery.data.falantes);
  }, [falantesQuery.data]);

  const speakers = useMemo(() => Object.keys(rascunho), [rascunho]);
  const temFalantes = speakers.length > 0;

  // D-1208: os nomes só vão ao servidor no "Salvar nomes"; fechar a caixa os perderia.
  const salvos = JSON.stringify(falantesQuery.data?.falantes ?? {});
  const sujo = JSON.stringify(rascunho) !== salvos;
  useAlteracaoPendente(temFalantes && sujo);

  const setNome = (sid: string, nome: string) =>
    setRascunho((prev) => ({ ...prev, [sid]: { ...prev[sid], nome } }));

  const setCanal = (sid: string) =>
    setRascunho((prev) =>
      Object.fromEntries(
        Object.entries(prev).map(([k, v]) => [k, { ...v, is_canal: k === sid }]),
      ),
    );

  return (
    <div className="flex flex-col gap-3 rounded-campo border border-fio-2 bg-painel-solido/40 p-3">
      <label className="flex items-start gap-2 text-xs text-fg-2">
        <input name="usar_diarizacao"
          type="checkbox"
          checked={usarDiarizacao}
          onChange={(e) => onToggleUsar(e.target.checked)}
          className="mt-0.5 h-4 w-4"
          aria-label="Usar diarização na análise"
        />
        <span className="flex-1">
          <span className="flex items-center gap-1.5 font-semibold text-fg">
            <Icon name="users" className="text-iris" /> Usar diarização de falantes
          </span>
          <span className="mt-0.5 block text-micro text-fg-3">
            Marca no prompt quem fala em cada trecho ({'['}CANAL{']'} vs. {'['}OUTRO{']'}) para a
            IA não misturar a fala do dono do canal com a fala reagida.
          </span>
        </span>
      </label>

      {usarDiarizacao && (
        <div className="flex flex-col gap-3 border-t border-fio-2 pt-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-micro text-fg-3">
              {temFalantes
                ? `${speakers.length} falante(s) identificado(s). Renomeie e marque quem é o canal.`
                : 'Ainda não diarizado. Rode a diarização sobre o áudio do vídeo.'}
            </span>
            <Button
              type="button"
              variant="secundario"
              size="pq"
              onClick={() => diarizar.mutate()}
              disabled={diarizar.isPending}
              className="shrink-0"
            >
              {diarizar.isPending ? (
                <Icon name="loader-2" className="animate-spin" />
              ) : (
                <Icon name="mic" />
              )}
              {temFalantes ? 'Re-diarizar' : 'Diarizar falantes'}
            </Button>
          </div>

          {temFalantes && (
            <div className="flex flex-col gap-2">
              {speakers.map((sid) => (
                <div key={sid} className="flex items-center gap-2">
                  <span className="w-24 shrink-0 font-mono text-micro text-fg-3">{sid}</span>
                  <Input name="nome"
                    value={rascunho[sid]?.nome ?? ''}
                    onChange={(e) => setNome(sid, e.target.value)}
                    placeholder="Nome (ex.: Pedro)"
                    className="h-8 flex-1 text-xs"
                  />
                  <label className="flex shrink-0 items-center gap-1 text-micro text-fg-2">
                    <input
                      type="radio"
                      name={`canal-${projetoId}`}
                      checked={Boolean(rascunho[sid]?.is_canal)}
                      onChange={() => setCanal(sid)}
                      className="h-3.5 w-3.5"
                    />
                    é o canal
                  </label>
                </div>
              ))}
              <div className="flex justify-end">
                <Button variant="secundario"
                  type="button"
                  size="pq"
                  onClick={() => salvar.mutate(rascunho)}
                  disabled={!sujo || salvar.isPending}
                >
                  {salvar.isPending ? (
                    <Icon name="loader-2" className="animate-spin" />
                  ) : (
                    <Icon name="save" />
                  )}
                  Salvar nomes
                </Button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
