import type { Schemas } from "../../api/client";

export type ScanFormat = NonNullable<Schemas["ScanItemAdd"]["format"]>;
export type Detection = { code: string; format: ScanFormat };
export type StopFn = () => void;

/** Starts decoding from a video element; returns a stop function. Injectable so tests
 * (and future native scanners) don't need a real camera. */
export type StartDecoder = (
  video: HTMLVideoElement,
  onDetect: (d: Detection) => void,
) => Promise<StopFn>;

const FORMAT_NAMES: Record<string, ScanFormat> = {
  EAN_13: "ean_13",
  EAN_8: "ean_8",
  UPC_A: "upc_a",
  UPC_E: "upc_e",
};

/** Default decoder: @zxing/browser, rear camera preferred, retail symbologies only. */
export const zxingDecoder: StartDecoder = async (video, onDetect) => {
  const [{ BrowserMultiFormatReader }, { BarcodeFormat, DecodeHintType }] = await Promise.all([
    import("@zxing/browser"),
    import("@zxing/library"),
  ]);
  const hints = new Map();
  hints.set(DecodeHintType.POSSIBLE_FORMATS, [
    BarcodeFormat.EAN_13,
    BarcodeFormat.EAN_8,
    BarcodeFormat.UPC_A,
    BarcodeFormat.UPC_E,
  ]);
  const reader = new BrowserMultiFormatReader(hints);
  const controls = await reader.decodeFromConstraints(
    { video: { facingMode: { ideal: "environment" } }, audio: false },
    video,
    (result) => {
      if (!result) return;
      const name = BarcodeFormat[result.getBarcodeFormat()];
      onDetect({ code: result.getText(), format: FORMAT_NAMES[name] ?? "unknown" });
    },
  );
  return () => {
    controls.stop();
    // Belt and braces: make sure every camera track is released (spec §6.1).
    const stream = video.srcObject;
    if (stream instanceof MediaStream) for (const track of stream.getTracks()) track.stop();
    video.srcObject = null;
  };
};
