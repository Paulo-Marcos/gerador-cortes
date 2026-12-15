// D-1233 (achado da auditoria do PR #474): o modelo de contraste dos testes de texto sobre a
// aurora pulava em silêncio o que não conhecia. Um `opacity-60` num pai, um texto em
// `text-iris` (medido com a cor do pai), o hover `bg-fg/[.26]` de uma pílula e a regra
// `.ap kbd` do `index.css` passavam sem entrar na conta. Aqui o modelo conhece cada classe que
// mexe em cor, fundo ou visibilidade, e o que ele não conhece reprova: medir errado em
// silêncio é pior do que não medir.
//
// Nada é número copiado: as cores saem do `tokens.css`, a cor da casca sai do `index.css` e
// os nomes das classes repetem o `theme.colors` do `tailwind.config.ts`.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

export type Rgb = [number, number, number];
export type Rgba = [number, number, number, number];

// ── as cores ─────────────────────────────────────────────────────
const tokensCss = readFileSync(resolve(__dirname, '../tokens.css'), 'utf-8');
const indexCss = readFileSync(resolve(__dirname, '../../index.css'), 'utf-8');

export function tema(seletor: string) {
  const i = tokensCss.indexOf(seletor);
  if (i < 0) throw new Error(`bloco ausente: ${seletor}`);
  const corpo = tokensCss.slice(tokensCss.indexOf('{', i) + 1, tokensCss.indexOf('}', i));
  const tokens = new Map([...corpo.matchAll(/(--cc-[\w-]+)\s*:\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]));
  const valor = (nome: string) => {
    const v = tokens.get(`--cc-${nome}`);
    if (!v) throw new Error(`token ausente: --cc-${nome}`);
    return v;
  };
  const cor = (nome: string): Rgba => {
    if (nome === 'white') return [255, 255, 255, 1];
    if (nome === 'black') return [0, 0, 0, 1];
    const v = valor(nome);
    const hex = v.match(/^#([0-9a-f]{6})$/i);
    if (hex) {
      const n = parseInt(hex[1], 16);
      return [(n >> 16) & 255, (n >> 8) & 255, n & 255, 1];
    }
    if (!/^rgba?\(/.test(v)) throw new Error(`token que o modelo não sabe ler: --cc-${nome}: ${v}`);
    const [r, g, b, a = 1] = v.slice(v.indexOf('(') + 1, v.lastIndexOf(')')).split(',').map(Number);
    return [r, g, b, a];
  };
  return { cor, numero: (nome: string) => Number(valor(nome)) };
}

export type Tema = ReturnType<typeof tema>;

export const TEMAS = { escuro: tema(":root[data-theme='dark']"), claro: tema(":root[data-theme='light']"), cinza: tema(":root[data-theme='cinza']") };

export const sobre = ([r, g, b, a]: Rgba, f: Rgb): Rgb => [
  r * a + f[0] * (1 - a),
  g * a + f[1] * (1 - a),
  b * a + f[2] * (1 - a),
];

export function contraste(a: Rgb, b: Rgb): number {
  const lum = (c: Rgb) => {
    const [r, g, bl] = c.map((v) => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

/** Branca e preta são os extremos de luminância de uma capa: cobrem qualquer imagem (D-1196). */
export const CAPAS: Rgb[] = [
  [255, 255, 255],
  [0, 0, 0],
];

/** O fundo da sala sem capa: o `bg` puro e sob cada halo. */
export function fundosSemCapa(t: Tema): Rgb[] {
  const bg = t.cor('bg').slice(0, 3) as Rgb;
  return [bg, sobre(t.cor('halo-iris'), bg), sobre(t.cor('halo-menta'), bg)];
}

/** O fundo da sala com a capa por cima, na força da aurora, sob cada combinação de halos. */
export function fundosDaAurora(t: Tema, capa: Rgb): Rgb[] {
  const bg = t.cor('bg').slice(0, 3) as Rgb;
  const comIris = sobre(t.cor('halo-iris'), bg);
  const bases = [bg, comIris, sobre(t.cor('halo-menta'), bg), sobre(t.cor('halo-menta'), comIris)];
  return bases.map((base) => sobre([...capa, t.numero('aurora-forca')], base));
}

/** O texto como literal dentro de uma RegExp: todo caractere especial escapado, a barra
 *  invertida também (um seletor como `.a\:b` a tem). */
export function escaparRegex(texto: string): string {
  return texto.replace(/[\\^$.*+?()[\]{}|/-]/g, '\\$&');
}

/** O miolo de uma regra do `index.css`, sem os comentários. */
function regra(seletor: string): string {
  const css = indexCss.replace(/\/\*[\s\S]*?\*\//g, '');
  const i = css.search(new RegExp(`(?:^|[{}])\\s*${escaparRegex(seletor)}\\s*\\{`));
  if (i < 0) throw new Error(`regra ausente no index.css: ${seletor}`);
  const inicio = css.indexOf('{', css.indexOf(seletor, i)) + 1;
  return css.slice(inicio, css.indexOf('}', inicio));
}

function tokenDa(seletor: string, propriedade: string): string {
  const m = new RegExp(`(?:^|[;\\s])${propriedade}\\s*:\\s*var\\(--cc-([\\w-]+)`).exec(regra(seletor));
  if (!m) throw new Error(`${seletor} sem ${propriedade} em token`);
  return m[1];
}

/** A cor que a casca (`.ap`) dá a quem não declara a sua. */
export const COR_DA_CASCA = tokenDa('.ap', 'color');
/** A regra `.ap kbd`: a tecla tem cor e fundo próprios. */
const KBD = { cor: tokenDa('.ap kbd', 'color'), fundo: tokenDa('.ap kbd', 'background') };
/** `.cc-vidro-casca`: o fundo padrão de `--cc-casca-fundo`. Com o vidro apagado ele vira
 *  `painel-solido`, opaco, que só aumenta o contraste. */
const VIDRO_DA_CASCA = /var\(--cc-casca-fundo,\s*var\(--cc-([\w-]+)\)\)/.exec(regra('.cc-vidro-casca'))?.[1] ?? '';

/** As regras do `index.css` que pintam (cor, fundo, opacidade, filtro), e o que o modelo faz
 *  com cada uma. Regra nova que pinte reprova o teste: o modelo não a conhece. */
export const REGRAS_QUE_O_MODELO_CONHECE: Record<string, string> = {
  '.ap': 'a cor de quem não declara a sua (COR_DA_CASCA); o fundo é a sala',
  '.ap kbd': 'a tecla: cor e fundo próprios, acima da classe sem variante',
  body: 'fica atrás do .ap, que repinta tudo',
  '::selection': 'só no texto selecionado, estado que o modelo não mede',
  '::-webkit-scrollbar-track': 'barra de rolagem, sem texto',
  '::-webkit-scrollbar-thumb': 'barra de rolagem, sem texto',
  '::-webkit-scrollbar-thumb:hover': 'barra de rolagem, sem texto',
  '.timeline-waveform-host ::part(scroll)::-webkit-scrollbar-track': 'barra de rolagem, sem texto',
  '.timeline-waveform-host ::part(scroll)::-webkit-scrollbar-thumb': 'barra de rolagem, sem texto',
  '.timeline-waveform-host ::part(scroll)::-webkit-scrollbar-thumb:hover': 'barra de rolagem, sem texto',
  '.timeline-native-scrollbar::-webkit-scrollbar-track': 'barra de rolagem, sem texto',
  '.timeline-native-scrollbar::-webkit-scrollbar-thumb': 'barra de rolagem, sem texto',
  '.timeline-native-scrollbar::-webkit-scrollbar-thumb:hover': 'barra de rolagem, sem texto',
  ".cc-fita[data-tom='curso']": 'a fita azul do Selo: medida em identidade.d1289.test.ts',
  ".cc-fita[data-tom='convite']": 'a fita do destaque do Selo: medida em identidade.d1289.test.ts',
  '.cc-vidro-casca': 'o fundo painel (VIDRO_DA_CASCA)',
};

/** Os seletores do `index.css` cujo miolo declara cor, fundo, opacidade ou filtro. */
export function regrasQuePintam(): string[] {
  const css = indexCss.replace(/\/\*[\s\S]*?\*\//g, '');
  return [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)]
    .filter((m) => /(?:^|[;\s])(?:color|background(?:-color|-image)?|opacity|filter|mix-blend-mode|-webkit-text-fill-color)\s*:/.test(m[2]))
    .map((m) => m[1].trim().split('\n').pop()!.trim());
}

// ── as classes ───────────────────────────────────────────────────
/** O nome da classe Tailwind → o token `--cc-*`, como no `theme.colors`. `true`: o token já
 *  traz o alfa e não aceita `/NN` (sem modificador o Tailwind nem gera a regra). */
const TOKEN_DA_CLASSE: Record<string, [token: string, translucido?: true]> = {
  white: ['white'],
  black: ['black'],
  app: ['bg'],
  'app-2': ['bg-2'],
  painel: ['painel', true],
  'painel-solido': ['painel-solido'],
  vidro: ['vidro', true],
  'vidro-2': ['vidro-2', true],
  'vidro-3': ['vidro-3', true],
  pop: ['pop', true],
  poco: ['poco', true],
  veu: ['veu', true],
  palco: ['palco'],
  fio: ['fio', true],
  'fio-2': ['fio-2', true],
  campo: ['fio-campo', true],
  fg: ['fg'],
  'fg-2': ['fg-2'],
  'fg-3': ['fg-3'],
  'fg-off': ['fg-off'],
  iris: ['iris'],
  'iris-2': ['iris-2'],
  'iris-suave': ['iris-suave', true],
  'iris-fio': ['iris-fio', true],
  'sobre-iris': ['sobre-iris'],
  'sobre-feixe': ['sobre-feixe'],
  'sobre-erro': ['sobre-erro'],
  ok: ['ok'],
  aviso: ['aviso'],
  erro: ['erro'],
  'erro-cheio': ['erro-cheio'],
  info: ['info'],
  fire: ['fire'],
  foco: ['foco'],
};

/** O feixe é degradê: mede-se cada parada. */
const FEIXE = ['feixe-a', 'feixe-b', 'feixe-c'];

/** Uma cor que o modelo sabe compor: um token com alfa, ou as paradas de um degradê. */
export type Cor = { tokens: string[]; alfa: number };

export type Leitura =
  | { tipo: 'neutra' }
  | { tipo: 'cor'; cor: Cor | 'herda' }
  | { tipo: 'fundo'; cor: Cor | null }
  | { tipo: 'desconhecida'; motivo: string };

const NEUTRA: Leitura = { tipo: 'neutra' };

/** Tamanho, peso, alinhamento e quebra: `text-*` que não é cor. */
const TEXTO_SEM_COR =
  /^text-(?:display|titulo|secao|linha|corpo|pequeno|micro|xs|sm|base|lg|xl|[2-9]xl|left|center|right|justify|start|end|ellipsis|clip|wrap|nowrap|balance|pretty|\[\d+(?:\.\d+)?(?:px|rem|em)\])$/;
/** Tamanho, posição e repetição da imagem de fundo: `bg-*` que não é cor. */
const FUNDO_SEM_COR =
  /^bg-(?:cover|contain|auto|center|top|bottom|left|right|no-repeat|repeat(?:-[xy])?|fixed|local|scroll|clip-\w+|origin-\w+|blend-\w+)$/;
/** Opacidade, mistura e filtro (a mesma família da guarda da D-1226). `backdrop-*` mexe no que
 *  está atrás, não no texto, e a sala já está na conta. */
const APAGA =
  /^-?(?:(?:text-opacity|opacity|mix-blend|brightness|contrast|saturate|hue-rotate)-|(?:filter|blur|grayscale|invert|sepia)(?:-|$)|\[(?:opacity|filter|-webkit-filter|mix-blend-mode):)/;

function lerCor(nome: string, modificador: string | undefined): Cor | string {
  if (nome === 'feixe' && !modificador) return { tokens: FEIXE, alfa: 1 };
  const token = TOKEN_DA_CLASSE[nome];
  if (!token) return `cor que o modelo não conhece: ${nome}`;
  if (!modificador) return { tokens: [token[0]], alfa: 1 };
  if (token[1]) return `${nome} já é translúcido e não aceita /${modificador}`;
  const alfa = Number(/^\[(.+)\]$/.exec(modificador)?.[1] ?? Number(modificador) / 100);
  return Number.isFinite(alfa) ? { tokens: [token[0]], alfa } : `alfa que o modelo não lê: /${modificador}`;
}

/** O que uma classe, sem variante, faz com a cor do texto que ela envolve. */
export function lerBase(base: string): Leitura {
  if (base === 'opacity-100') return NEUTRA;
  if (APAGA.test(base)) return { tipo: 'desconhecida', motivo: 'apaga o texto: o modelo não mede opacidade, mistura nem filtro' };
  if (/^\[(?:color|background(?:-color|-image)?|-webkit-text-fill-color):/.test(base))
    return { tipo: 'desconhecida', motivo: 'cor arbitrária' };
  if (base.startsWith('text-')) {
    // D-1289: a palavra acesa do título pesa mais e não muda de cor.
    if (TEXTO_SEM_COR.test(base) || base === 'text-feixe') return NEUTRA;
    if (base === 'text-current' || base === 'text-inherit') return { tipo: 'cor', cor: 'herda' };
    const m = /^text-([\w-]+?)(?:\/(\d+|\[[\d.]+\]))?$/.exec(base);
    const cor = m ? lerCor(m[1], m[2]) : 'cor arbitrária';
    return typeof cor === 'string' ? { tipo: 'desconhecida', motivo: cor } : { tipo: 'cor', cor };
  }
  if (base.startsWith('bg-')) {
    if (FUNDO_SEM_COR.test(base)) return NEUTRA;
    if (base === 'bg-none' || base === 'bg-transparent') return { tipo: 'fundo', cor: null };
    const m = /^bg-([\w-]+?)(?:\/(\d+|\[[\d.]+\]))?$/.exec(base);
    const cor = m ? lerCor(m[1], m[2]) : 'fundo arbitrário';
    return typeof cor === 'string' ? { tipo: 'desconhecida', motivo: cor } : { tipo: 'fundo', cor };
  }
  return NEUTRA;
}

/** Os estados que o modelo mede: em repouso, com o ponteiro em cima e apertado (o `active:`
 *  vale com o ponteiro em cima, e o Tailwind o gera depois do `hover:`). */
export type Estado = 'repouso' | 'pairando' | 'pressionado';
const ESTADOS: Estado[] = ['repouso', 'pairando', 'pressionado'];

/** Variantes que não pintam o texto em nenhum estado medido: o pseudo-elemento é outra caixa
 *  (o anel do `Anel` é recortado por máscara e não fica atrás do número) e o desativado não
 *  tem piso de contraste na WCAG (1.4.3, "inactive user interface component"). */
const VARIANTE_FORA = /^(?:before|after|placeholder|file|marker|selection|disabled|group-disabled|peer-disabled)$/;
const VARIANTE_PAIRANDO = /^(?:hover|group-hover)$/;

/** Separa `hover:!bg-vidro` em variantes e base. A variante arbitrária (`[&>p]:`) pode ter `:`
 *  dentro dos colchetes. */
export function partes(classe: string): { variantes: string[]; base: string } {
  const variantes: string[] = [];
  let resto = classe;
  for (;;) {
    const m = /^(\[[^\]]*\]|[\w-]+(?:-\[[^\]]*\])?(?:\/[\w-]+)?):/.exec(resto);
    if (!m) break;
    variantes.push(m[1]);
    resto = resto.slice(m[0].length);
  }
  return { variantes, base: resto.replace(/^!/, '') };
}

// ── o HTML ───────────────────────────────────────────────────────
export type Elemento = { tag: string; classes: string[]; estilo: string; atributos: Record<string, string> };

/** `pais` são as classes de cada pai, de fora para dentro; `elementos` traz também a tag, o
 *  `style` e os atributos, que o modelo precisa (a regra `.ap kbd`, a cor posta à mão, o
 *  `aria-current` que acende a pílula). */
export type Texto = { texto: string; pais: string[][]; elementos: Elemento[] };

const VAZIO = /^(?:img|input|br|hr|meta|link|area|base|col|embed|source|track|wbr)$/;

/** Cada texto do HTML com todos os pais, de fora para dentro. */
export function textosDo(html: string): Texto[] {
  const achados: Texto[] = [];
  const pilha: Elemento[] = [];
  for (const m of html.replace(/<!-- -->/g, '').matchAll(/<(\/?)([a-zA-Z][\w-]*)((?:"[^"]*"|[^">])*?)(\/?)>|([^<]+)/g)) {
    const [, fecha, tag, attrs, sozinho, solto] = m;
    if (solto !== undefined) {
      if (solto.trim()) achados.push({ texto: solto.trim(), pais: pilha.map((e) => e.classes), elementos: [...pilha] });
    } else if (fecha) pilha.pop();
    else if (!sozinho && !VAZIO.test(tag)) {
      const atributos = Object.fromEntries([...attrs.matchAll(/\s([\w:-]+)(?:="([^"]*)")?/g)].map((a) => [a[1], a[2] ?? '']));
      const { class: classe = '', style = '' } = atributos;
      pilha.push({ tag, classes: classe.split(/\s+/).filter(Boolean), estilo: style, atributos });
    }
  }
  return achados;
}

/** `aria-[current=true]`, `aria-pressed`, `data-[estado=x]`: o estado está escrito no HTML, e
 *  o modelo lê se a variante vale. `null` quando a variante não é de atributo. */
function casaAtributo(e: Elemento, variante: string): boolean | null {
  const m = /^(aria|data)-(?:\[([\w-]+)(?:=([^\]]*))?\]|([\w-]+))$/.exec(variante);
  if (!m) return null;
  const valor = e.atributos[`${m[1]}-${m[2] ?? m[4]}`];
  const esperado = m[3]?.replace(/^["']|["']$/g, '') ?? (m[1] === 'aria' && m[4] ? 'true' : undefined);
  return esperado === undefined ? valor !== undefined : valor === esperado;
}

/** Em que estado a classe vale: `null` quando não vale (o atributo não casa) ou não pinta o
 *  texto em nenhum estado medido; o motivo quando pinta num estado que o modelo não mede (foco,
 *  pressão, tela larga, tema por classe). */
function estadoDa(variantes: string[], e: Elemento, pais: Elemento[]): Estado | null | { motivo: string } {
  const resto: string[] = [];
  for (const v of variantes) {
    const doProprio = casaAtributo(e, v);
    if (doProprio !== null) {
      if (!doProprio) return null;
      continue;
    }
    // `group-aria-[current=true]:` vale quando um pai `group` tem o atributo.
    const deGrupo = /^group-(.+)$/.exec(v)?.[1];
    if (deGrupo && casaAtributo(e, deGrupo) !== null) {
      const grupos = pais.filter((p) => p.classes.some((c) => c === 'group' || c.startsWith('group/')));
      if (!grupos.some((g) => casaAtributo(g, deGrupo))) return null;
      continue;
    }
    resto.push(v);
  }
  if (!resto.length) return 'repouso';
  if (resto.some((v) => VARIANTE_FORA.test(v))) return null;
  if (resto.length === 1 && VARIANTE_PAIRANDO.test(resto[0])) return 'pairando';
  if (resto.length === 1 && resto[0] === 'active') return 'pressionado';
  return { motivo: `estado que o modelo não mede: ${resto.join(':')}:` };
}

/** O `style` posto à mão que mexe na cor vista. Variável CSS (`--dot`) não pinta nada sozinha. */
const ESTILO_QUE_PINTA = /(?:^|;)\s*(?:color|background(?:-color|-image)?|opacity|filter|-webkit-filter|mix-blend-mode)\s*:/;

/** Como o elemento pinta, por estado: a cor e o fundo que ele declara. */
type Pintura = Record<Estado, { cor?: Cor | 'herda'; fundo?: Cor | null }>;

function nomeDo(e: Elemento): string {
  return `${e.tag}.${e.classes.slice(0, 3).join('.')}`;
}

/** Lê o elemento (com os pais, para o `group-*`) e REPROVA, lançando, o que mexe na cor e o
 *  modelo não conhece. */
export function pinturaDo(e: Elemento, pais: Elemento[] = []): Pintura {
  const p: Pintura = { repouso: {}, pairando: {}, pressionado: {} };
  if (ESTILO_QUE_PINTA.test(e.estilo)) throw new Error(`${nomeDo(e)}: style="${e.estilo}": cor posta à mão`);
  // A classe da casca é de `@layer components`: a utilidade `bg-*` do mesmo elemento vence.
  if (e.classes.includes('cc-vidro-casca')) p.repouso.fundo = { tokens: [VIDRO_DA_CASCA], alfa: 1 };
  // `.ap kbd` (0,1,1) vence a classe de cor sem variante (0,1,0); o `hover:` (0,2,0) vence a regra.
  const kbd = e.tag === 'kbd';
  if (kbd) {
    p.repouso.cor = { tokens: [KBD.cor], alfa: 1 };
    p.repouso.fundo = { tokens: [KBD.fundo], alfa: 1 };
  }
  for (const classe of e.classes) {
    const { variantes, base } = partes(classe);
    const leitura = lerBase(base);
    if (leitura.tipo === 'neutra') continue;
    // O estado antes da base: `before:[background:...]` pinta outra caixa e não pesa na conta.
    const estado = estadoDa(variantes, e, pais);
    if (estado === null) continue;
    if (leitura.tipo === 'desconhecida') throw new Error(`${nomeDo(e)}: ${classe}: ${leitura.motivo}`);
    if (typeof estado === 'object') throw new Error(`${nomeDo(e)}: ${classe}: ${estado.motivo}`);
    if (kbd && estado === 'repouso' && !variantes.length) continue;
    if (leitura.tipo === 'cor') p[estado].cor = leitura.cor;
    else p[estado].fundo = leitura.cor;
  }
  return p;
}

/** As pinturas de cada pai do texto, de fora para dentro. */
const pinturas = (achado: Texto) => achado.elementos.map((e, i) => pinturaDo(e, achado.elementos.slice(0, i)));

/** A pintura no estado: o que o `hover:` declara troca o de repouso, e o `active:`, os dois. */
function no(p: Pintura, estado: Estado) {
  if (estado === 'repouso') return p.repouso;
  const pairando = { ...p.repouso, ...p.pairando };
  return estado === 'pairando' ? pairando : { ...pairando, ...p.pressionado };
}

/** A cor do texto: a do elemento mais de dentro que declara uma; sem nenhuma, a da casca. */
export function corDe(achado: Texto, estado: Estado = 'repouso'): Cor {
  for (const p of pinturas(achado).reverse()) {
    const cor = no(p, estado).cor;
    if (cor && cor !== 'herda') return cor;
  }
  return { tokens: [COR_DA_CASCA], alfa: 1 };
}

/** As superfícies de baixo para cima, já lidas. */
export function superficies(achado: Texto, estado: Estado = 'repouso'): Cor[] {
  return pinturas(achado).flatMap((p) => {
    const fundo = no(p, estado).fundo;
    return fundo ? [fundo] : [];
  });
}

const nomeDaCor = (c: Cor) => c.tokens.join('|') + (c.alfa < 1 ? `/${c.alfa}` : '');

/** "texto: cor sobre superfície + superfície", para a mensagem do teste. */
export function descrever(achado: Texto): string {
  const pilha = superficies(achado).map(nomeDaCor).join(' + ') || 'a aurora nua';
  return `${achado.texto}: ${nomeDaCor(corDe(achado))} sobre ${pilha}`;
}

/** Todas as cores possíveis de um degradê, com o alfa da classe. */
const variacoes = (t: Tema, c: Cor): Rgba[] =>
  c.tokens.map((token) => {
    const [r, g, b, a] = t.cor(token);
    return [r, g, b, a * c.alfa];
  });

/** O pior contraste do texto sobre os fundos dados, em cada estado medido. */
export function piorSobre(t: Tema, achado: Texto, fundos: Rgb[]): number {
  return Math.min(
    ...ESTADOS.flatMap((estado) => {
      const pilha = superficies(achado, estado);
      const cores = variacoes(t, corDe(achado, estado));
      return fundos.flatMap((sala) =>
        pilha
          .reduce<Rgb[]>((fs, s) => fs.flatMap((f) => variacoes(t, s).map((v) => sobre(v, f))), [sala])
          .flatMap((fundo) => cores.map((cor) => contraste(sobre(cor, fundo), fundo))),
      );
    }),
  );
}

/** O pior contraste do texto com qualquer capa atrás. */
export function pior(t: Tema, achado: Texto): number {
  return piorSobre(t, achado, CAPAS.flatMap((capa) => fundosDaAurora(t, capa)));
}
