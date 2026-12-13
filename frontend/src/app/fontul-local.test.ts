import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

// Plicul 273: fontul Geist stă în depozit (next/font/local); construirea nu mai descarcă nimic de la Google.
const frontendRoot = path.resolve(__dirname, "../..");
const srcDir = path.join(frontendRoot, "src");
const appDir = path.join(srcDir, "app");
const fontsDir = path.join(appDir, "fonts");
const layoutFile = path.join(appDir, "layout.tsx");
const thisFile = path.join(appDir, "fontul-local.test.ts");

// Șirurile căutate sunt scrise pe bucăți, ca testul să nu se găsească pe sine.
const GOOGLE_LOADER = "next/font/" + "google";
const LOCAL_LOADER = "next/font/" + "local";
const GOOGLE_CSS_HOST = "fonts." + "googleapis.com";
const GOOGLE_FILE_HOST = "fonts." + "gstatic.com";

const FONT_SHA256 = "3626eba547294501c8a4d662c7d9ea3b49734409a4c5a1ccf12fa86429b1687e";
const FONT_BYTES = 69488;
const LICENSE_SHA256 = "930853ee1daa68554d9e35c8a9175affb74f699fad9a5da6ee5ebe76379d9137";

function sha256(file: string): string {
  return createHash("sha256").update(readFileSync(file)).digest("hex");
}

function sourceFiles(dir: string): string[] {
  const out: string[] = [];
  for (const name of readdirSync(dir)) {
    const full = path.join(dir, name);
    if (statSync(full).isDirectory()) {
      out.push(...sourceFiles(full));
    } else if (/\.(ts|tsx|js|jsx|mjs|cjs|css)$/.test(name)) {
      out.push(full);
    }
  }
  return out;
}

describe("fontul ecranelor, ținut în depozit (plicul 273)", () => {
  it("layout nu mai cere fontul de la Google", () => {
    const layout = readFileSync(layoutFile, "utf8");
    expect(layout.includes(GOOGLE_LOADER)).toBe(false);
    expect(layout.split(`from "${LOCAL_LOADER}"`).length - 1).toBe(1);
  });

  it("fontul e în depozit, cu amprenta știută", () => {
    const font = path.join(fontsDir, "Geist-Variable.woff2");
    expect(existsSync(font)).toBe(true);
    const bytes = readFileSync(font);
    expect(bytes.subarray(0, 4).toString("latin1")).toBe("wOF2");
    expect(bytes.length).toBe(FONT_BYTES);
    expect(sha256(font)).toBe(FONT_SHA256);
  });

  it("licența OFL stă lângă font", () => {
    const license = path.join(fontsDir, "LICENSE-Geist.txt");
    expect(existsSync(license)).toBe(true);
    const text = readFileSync(license, "utf8");
    expect(text).toContain("SIL Open Font License, Version 1.1");
    expect(text).toContain("Copyright (c) 2023 Vercel");
    expect(sha256(license)).toBe(LICENSE_SHA256);
  });

  it("nicio adresă Google în ecrane", () => {
    const configs = readdirSync(frontendRoot)
      .filter((name) => name.startsWith("next.config."))
      .map((name) => path.join(frontendRoot, name));
    const files = [...sourceFiles(srcDir), ...configs].filter((file) => file !== thisFile);
    const hits = files.filter((file) => {
      const text = readFileSync(file, "utf8");
      return [GOOGLE_LOADER, GOOGLE_CSS_HOST, GOOGLE_FILE_HOST].some((needle) => text.includes(needle));
    });
    expect(hits.map((file) => path.relative(frontendRoot, file))).toEqual([]);
  });

  it("pază: aceeași variabilă și aceleași greutăți", () => {
    const layout = readFileSync(layoutFile, "utf8");
    expect(layout).toContain('"--font-geist"');
    for (const weight of ['"400"', '"500"', '"600"', '"700"']) {
      expect(layout).toContain(weight);
    }
    expect(layout).toContain("geist.variable");
  });

  it("pază: variabila e folosită în CSS", () => {
    const css = readFileSync(path.join(appDir, "globals.css"), "utf8");
    expect(css).toContain("var(--font-geist)");
  });
});
