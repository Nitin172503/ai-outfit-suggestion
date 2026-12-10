// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { fitWithin, MAX_UPLOAD_MB, prepareUpload } from "./prepareUpload";

describe("fitWithin", () => {
  it("scales the long edge down and keeps the aspect ratio", () => {
    expect(fitWithin(4000, 3000, 1600)).toEqual({ width: 1600, height: 1200 });
    expect(fitWithin(3000, 4000, 1600)).toEqual({ width: 1200, height: 1600 });
  });
  it("never scales up", () => {
    expect(fitWithin(800, 600, 1600)).toEqual({ width: 800, height: 600 });
  });
});

describe("prepareUpload", () => {
  it("passes small files through untouched", async () => {
    const file = new File(["x"], "a.jpg", { type: "image/jpeg" });
    expect(await prepareUpload(file)).toBe(file);
  });
  it("rejects a zip over the limit with a helpful message", async () => {
    const big = new File([new Uint8Array(MAX_UPLOAD_MB * 1024 * 1024 + 1)], "closet.zip", { type: "application/zip" });
    await expect(prepareUpload(big)).rejects.toThrow("split the zip");
  });
});
