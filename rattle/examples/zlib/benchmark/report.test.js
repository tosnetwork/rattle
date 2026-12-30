// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

import { expect, test } from "bun:test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { CODECS, STREAMS } from "./codecs.js";

function timings(files) {
  const rows = [];
  for (const file of files) {
    for (const codec of ["rattle-faster", "zlib"]) {
      const { first, last, builds } = CODECS[codec];
      for (const repeat of [1, 2]) {
        const add = (action, setting) => {
          const ns = codec === "zlib" ? 20000 : 10000;
          rows.push([repeat, 1, "warm", "zlib", action, codec, builds[0], setting, file, 40000, 30000, ns]);
        };
        for (let level = first; level <= last; level++) add("compress", level);
        for (const stream of STREAMS) add("decompress", stream);
      }
    }
  }
  return rows;
}

function report(rows) {
  return withResults(cwd => generate(cwd, rows));
}

function withResults(run) {
  const cwd = fs.mkdtempSync(path.join(os.tmpdir(), "zlib-report-"));
  try {
    fs.mkdirSync(path.join(cwd, "results"));
    return run(cwd);
  } finally {
    fs.rmSync(cwd, { recursive: true, force: true });
  }
}

function generate(cwd, rows) {
  const results = path.join(cwd, "results");
  fs.writeFileSync(path.join(results, "machine.txt"), "Model name: synthetic\n");
  const csv = ["repeat,core,kind,format,action,codec,build,setting,file,size,coded,times", ...rows.map(row => row.join(","))];
  fs.writeFileSync(path.join(results, "timings.csv"), csv.join("\n"));
  const output = Bun.spawnSync([process.execPath, path.join(import.meta.dir, "report.js")], { cwd });
  if (!output.success) throw new Error(output.stderr.toString());
  const text = fs.readFileSync(path.join(results, "report.md"), "utf8");
  expect(text).not.toMatch(/NaN|Infinity/);
  return text;
}

test("reruns retire only charts for excluded and absent groups", () => {
  withResults(cwd => {
    const rows = timings(["corpus/silesia/xml", "corpus/silesia/samba"]);
    const keep = timings(["corpus/canterbury/alice29.txt"]);
    const charts = set => ["compress", "decompress"].map(action =>
      path.join(cwd, "results", `${action}-warm-zlib-${set}.svg`));
    const note = path.join(cwd, "results", "personal.svg");
    fs.writeFileSync(note, "keep");
    for (const partial of [rows.slice(1), []]) {
      generate(cwd, [...rows, ...keep]);
      for (const file of charts("silesia")) expect(fs.existsSync(file)).toBe(true);
      generate(cwd, [...partial, ...keep]);
      for (const file of charts("silesia")) expect(fs.existsSync(file)).toBe(false);
      for (const file of charts("canterbury")) expect(fs.existsSync(file)).toBe(true);
      expect(fs.readFileSync(note, "utf8")).toBe("keep");
    }
  });
});

function leads(text) {
  return text.split("\n").filter(line => line.startsWith("| rattle-faster |") && line.split("|").length === 4);
}

test("all Canterbury files share a download", () => {
  const manifest = fs.readFileSync(path.join(import.meta.dir, "corpus.sha256"), "utf8");
  const files = manifest.split("\n").map(line => line.split(/ +/)[1]).filter(file => file?.startsWith("corpus/canterbury/"));
  expect(files).toHaveLength(11);
  const text = report(timings(files));
  expect(text).toContain("2 repeats per input");
  expect(leads(text)).toEqual(Array(3).fill("| rattle-faster | 2.00 |"));
});

test("separate Silesia downloads retain the range", () => {
  const text = report(timings(["corpus/silesia/xml", "corpus/silesia/samba"]));
  expect(leads(text)).toEqual(Array(3).fill("| rattle-faster | 2.00 (2.00–2.00) |"));
});

test("exclude incomplete groups and report the reason", () => {
  const rows = timings(["corpus/silesia/xml", "corpus/silesia/samba"]);
  for (const incomplete of [rows.slice(1), rows.slice(0, -1)]) {
    const text = report(incomplete);
    expect(text).toContain("2 expected repeats) due to missing or invalid repeats");
    expect(leads(text)).toEqual([]);
  }
  const missing = report(rows.filter(row => row[7] !== STREAMS[0]));
  expect(missing).toContain("due to missing files");
  expect(leads(missing)).toEqual([]);
});

test("one file without siblings also gives only a point estimate", () => {
  const text = report(timings(["corpus/silesia/xml"]));
  expect(leads(text)).toEqual(Array(3).fill("| rattle-faster | 2.00 |"));
});

test("a warm job with no other batch fails before running a codec", () => {
  const job = { repeat: 1, kind: "warm", format: "zlib", batch: ["sources.txt"], other: [] };
  const output = Bun.spawnSync([process.execPath, "time-batch.js", "0", JSON.stringify(job)], { cwd: import.meta.dir });
  expect(output.success).toBe(false);
  expect(output.stderr.toString()).toContain("a warm run needs a separate batch");
  expect(output.stdout.length).toBe(0);
});
