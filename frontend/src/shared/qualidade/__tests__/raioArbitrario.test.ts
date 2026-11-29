// Catraca de design `raioArbitrario` (D-1194; DIRECAO §4.4). Com o upgrade.css apagado (D-1191),
// `rounded-[Npx]` vale o que está escrito: sem esta catraca a escala de raios volta a se dissolver.
// A definição mora aqui, e não em `definicoes.ts`, que é travado (testes-sao-contrato).
import { registrarCatraca } from './catraca';

const RAIO_SOLTO = /\brounded(?:-(?:t|r|b|l|s|e|tl|tr|br|bl|ss|se|es|ee))?-\[(?!inherit\])/g;

registrarCatraca({
  nome: 'raioArbitrario',
  porque:
    'Use a escala de raios: `rounded-etiqueta` (6), `ladrilho` (9), `campo` (12), `capa` (14), `bloco` (16), `cartao` (20), `painel` (24), `dialogo` (26) ou `pilula`',
  alvo: /\.(tsx?|css)$/,
  // Aviso em comentário não é uso.
  contar: (texto) =>
    (texto.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(?<![:\w'"`])\/\/[^\n]*/g, '').match(RAIO_SOLTO) ?? []).length,
  // Só o que desenha o quadro do vídeo (§9.4): ali o raio é geometria do vídeo.
  isentos: [
    /^src\/shared\/palco\//,
    /^src\/features\/shorts\/(?:DefinirPalcoModal|LegendaPrevia|GanchoPrevia|PalcoPrevia)\.tsx$/,
    /^src\/upgrade\/MolduraDeVideo\.tsx$/,
  ],
  exemplos: [
    ['className="rounded-[8px] rounded-l-[6px] hover:rounded-tr-[3px] rounded-[var(--r)]"', 4],
    // `inherit` não é raio solto: acompanha o do pai.
    ['className="rounded-[inherit] rounded-ladrilho rounded-full rounded"', 0],
    ['// rounded-[8px]\n/* rounded-[9px] */', 0],
  ],
});
