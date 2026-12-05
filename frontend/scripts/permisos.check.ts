import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import { PERMISOS } from "../src/utils/permisos";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function flattenStrings(obj: unknown): string[] {
  if (typeof obj === "string") return [obj];
  if (typeof obj === "object" && obj !== null) {
    return Object.values(obj).flatMap(flattenStrings);
  }
  return [];
}

const backendCatalogPath = path.resolve(
  __dirname,
  "../../backend/apps/core/permissions_catalog.py",
);
const backendSource = fs.readFileSync(backendCatalogPath, "utf-8");
const backendCodes = new Set(
  [...backendSource.matchAll(/\("([a-z0-9_]+:[a-z0-9_]+:[a-z0-9_]+)"\s*,/g)].map((m) => m[1]),
);

const frontendCodes = flattenStrings(PERMISOS);
const missing = frontendCodes.filter((code) => !backendCodes.has(code));

if (missing.length > 0) {
  console.error("❌ Permisos definidos en frontend que NO existen en backend:", missing);
  process.exit(1);
}

console.log(
  `✅ Sincronización de permisos OK: ${frontendCodes.length} códigos del frontend verificados contra ${backendCodes.size} del backend.`,
);
