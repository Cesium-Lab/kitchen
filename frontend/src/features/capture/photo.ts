/**
 * Shrink a picked photo in the browser before upload (phones produce 3–12 MB files).
 * The server re-encodes everything anyway and strips metadata; this only saves upload
 * time. Falls back to the original file where canvas decoding isn't available.
 */
export const MAX_EDGE = 1600;
export const ACCEPTED_TYPES = "image/jpeg,image/png,image/webp";

export async function prepareForUpload(file: File, maxEdge = MAX_EDGE): Promise<Blob> {
  if (typeof createImageBitmap !== "function" || typeof document === "undefined") return file;
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, maxEdge / Math.max(bitmap.width, bitmap.height));
    if (scale === 1 && file.size < 1_500_000) {
      bitmap.close();
      return file;
    }
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    const context = canvas.getContext("2d");
    if (!context) return file;
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    const blob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob(resolve, "image/jpeg", 0.85);
    });
    return blob ?? file;
  } catch {
    return file;
  }
}
