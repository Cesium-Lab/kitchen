import { useEffect, useRef, useState, type ReactElement } from "react";

import { secondaryButton } from "../../components/Section";
import { createCooldown } from "./cooldown";
import { zxingDecoder, type Detection, type StartDecoder } from "./decoder";

type Props = {
  onDetect: (detection: Detection) => void;
  /** "batch" keeps scanning; "single" stops after the first accepted code. */
  mode: "batch" | "single";
  decoder?: StartDecoder;
  cooldownMs?: number;
};

/** Camera opens only after a user gesture and every track stops on unmount. When the
 * camera is denied or unsupported, the caller's manual entry remains the fallback. */
export function CameraScanner({
  onDetect,
  mode,
  decoder = zxingDecoder,
  cooldownMs = 2000,
}: Props): ReactElement {
  const video = useRef<HTMLVideoElement>(null);
  const stop = useRef<(() => void) | null>(null);
  const onDetectRef = useRef(onDetect);
  const [state, setState] = useState<"idle" | "starting" | "on" | "error">("idle");
  const [lastCode, setLastCode] = useState<string | null>(null);

  useEffect(() => {
    onDetectRef.current = onDetect;
  }, [onDetect]);

  const halt = (): void => {
    stop.current?.();
    stop.current = null;
  };

  useEffect(() => halt, []); // stop the camera when the component unmounts

  const start = async (): Promise<void> => {
    if (!video.current) return;
    setState("starting");
    const accept = createCooldown(cooldownMs);
    try {
      stop.current = await decoder(video.current, (detection) => {
        if (!accept(detection.code)) return;
        setLastCode(detection.code);
        onDetectRef.current(detection);
        if (mode === "single") {
          halt();
          setState("idle");
        }
      });
      setState("on");
    } catch {
      halt();
      setState("error");
    }
  };

  return (
    <div className="space-y-2">
      <video
        ref={video}
        muted
        playsInline
        aria-label="Camera preview"
        hidden={state !== "on" && state !== "starting"}
        className="w-full max-w-md rounded-lg bg-black"
      />
      <div className="flex flex-wrap items-center gap-2">
        {state === "on" || state === "starting" ? (
          <button
            type="button"
            onClick={() => {
              halt();
              setState("idle");
            }}
            className={secondaryButton}
          >
            Stop camera
          </button>
        ) : (
          <button type="button" onClick={() => void start()} className={secondaryButton}>
            {mode === "batch" ? "Start camera" : "Scan with camera"}
          </button>
        )}
        <p role="status" aria-live="polite" className="text-sm text-text-muted">
          {state === "on"
            ? lastCode
              ? `Scanned ${lastCode}. Keep going.`
              : "Point the camera at a barcode."
            : null}
          {state === "error"
            ? "Camera unavailable or permission denied. Type the barcode instead."
            : null}
        </p>
      </div>
    </div>
  );
}
