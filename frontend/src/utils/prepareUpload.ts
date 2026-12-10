// Phone photos are often 3–10 MB, but the server only keeps a 1600px JPEG.
// Shrinking in the browser makes uploads fast on mobile data and keeps them
// under hosting request-size limits.

export const MAX_UPLOAD_MB = Number(import.meta.env.VITE_MAX_UPLOAD_MB ?? 15);
const MAX_DIM = 1600;
const SHRINK_ABOVE_BYTES = 1024 * 1024;

export function fitWithin(width: number, height: number, max: number) {
  const scale = Math.min(1, max / Math.max(width, height));
  return { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) };
}

export function tooLargeMessage(name: string) {
  return `${name} is larger than ${MAX_UPLOAD_MB}MB. Upload photos directly (several at once is fine) or split the zip.`;
}

async function shrink(file: File): Promise<File> {
  if (!file.type.startsWith("image/") || file.size <= SHRINK_ABOVE_BYTES) return file;
  try {
    // "from-image" applies the camera's rotation before we re-encode.
    const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
    const { width, height } = fitWithin(bitmap.width, bitmap.height, MAX_DIM);
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) return file;
    ctx.fillStyle = "#fff"; // transparent PNGs flatten to white, not black
    ctx.fillRect(0, 0, width, height);
    ctx.drawImage(bitmap, 0, 0, width, height);
    bitmap.close();
    const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", 0.88));
    if (!blob || blob.size >= file.size) return file;
    return new File([blob], file.name.replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" });
  } catch {
    return file; // undecodable here: let the server validate and explain
  }
}

/** Returns a file ready to send, or throws with a message for the user. */
export async function prepareUpload(file: File): Promise<File> {
  const ready = await shrink(file);
  if (ready.size > MAX_UPLOAD_MB * 1024 * 1024) throw new Error(tooLargeMessage(file.name));
  return ready;
}
