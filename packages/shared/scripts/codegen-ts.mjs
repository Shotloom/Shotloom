// Rigenera i tipi TypeScript dai JSON Schema in packages/schemas.
// Uso: pnpm --filter @shotloom/shared codegen   (oppure `pnpm codegen` dalla root)
import { readdirSync, mkdirSync } from "node:fs";
import { writeFile } from "node:fs/promises";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { compileFromFile } from "json-schema-to-typescript";

const here = dirname(fileURLToPath(import.meta.url));
const schemasDir = join(here, "..", "..", "schemas");
const outDir = join(here, "..", "typescript");
mkdirSync(outDir, { recursive: true });

const files = readdirSync(schemasDir)
  .filter((f) => f.endsWith(".schema.json"))
  .sort();

for (const file of files) {
  const ts = await compileFromFile(join(schemasDir, file));
  const name = file.replace(".schema.json", "");
  await writeFile(join(outDir, `${name}.ts`), ts);
  console.log(`${file} -> typescript/${name}.ts`);
}
console.log(`Fatto: ${files.length} schemi.`);
