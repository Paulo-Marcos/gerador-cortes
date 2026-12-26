// O Remotion ouve o `window` ao ser importado (desde a 4.0.540). Vários testes fazem
// `window = globalThis`, e o global do Node não tem os ouvintes que todo navegador tem.
globalThis.addEventListener ??= () => undefined;
globalThis.removeEventListener ??= () => undefined;
