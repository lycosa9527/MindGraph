import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const extensionRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

/**
 * @param {string} relPath
 * @param {string} exportName
 */
function loadModule(relPath, exportName) {
  const code = fs.readFileSync(path.resolve(extensionRoot, relPath), "utf8");
  const fn = new Function("globalThis", "self", `${code}\nreturn globalThis.${exportName};`);
  return fn(globalThis, globalThis);
}

describe("popup resume", () => {
  const job = loadModule("popup-job.js", "MindGraphPopupJob");

  it("keeps a known popup tab", () => {
    expect(job.acceptedTab("download")).toBe("download");
    expect(job.acceptedTab("mindmate")).toBe("mindmate");
    expect(job.acceptedTab("elsewhere")).toBe("generate");
  });

  it("keeps a live job and a finished result, and drops a dead run", () => {
    const now = Date.now();
    const live = { active: true, stage: "sending", at: now };
    expect(job.resolveJob(live, null)).toBe(live);
    const done = { active: false, ok: true, at: now };
    expect(job.resolveJob(null, done)).toBe(done);
    expect(job.resolveJob(null, { active: true, stage: "reading", at: now })).toBe(null);
    expect(job.resolveJob(null, { active: false, ok: true, at: now - 31 * 60 * 1000 })).toBe(null);
  });
});
