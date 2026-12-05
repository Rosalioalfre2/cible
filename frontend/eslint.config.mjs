import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

export default [
  ...nextVitals,
  ...nextTs,
  {
    // shortcut: reglas nuevas del compilador de React 19 en aviso, pasarlas a error al refactorizar los efectos
    rules: { "react-hooks/set-state-in-effect": "warn", "react-hooks/refs": "warn" },
  },
  { ignores: [".next/**", "src/types/crm.api.ts"] },
];
