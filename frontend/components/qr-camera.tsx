"use client";

import jsQR from "jsqr";
import { useEffect, useRef, useState } from "react";

export function QrCamera({ onCode }: { onCode: (code: string) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const handler = useRef(onCode);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    handler.current = onCode;
  }, [onCode]);

  useEffect(() => {
    let stream: MediaStream | null = null;
    let timer: ReturnType<typeof setInterval> | undefined;
    let stopped = false;
    const canvas = document.createElement("canvas");
    // A code held in front of the lens must not be submitted over and over.
    let last = { code: "", at: 0 };

    async function start() {
      if (!navigator.mediaDevices) {
        setError("The camera needs HTTPS or localhost. Type or scan the code instead.");
        return;
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      } catch {
        setError("Camera access was not allowed. Type or scan the code instead.");
        return;
      }
      if (stopped || !video.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      video.current.srcObject = stream;
      await video.current.play().catch(() => undefined);
      timer = setInterval(() => {
        const source = video.current;
        if (!source?.videoWidth) return;
        canvas.width = source.videoWidth;
        canvas.height = source.videoHeight;
        const context = canvas.getContext("2d", { willReadFrequently: true })!;
        context.drawImage(source, 0, 0);
        const image = context.getImageData(0, 0, canvas.width, canvas.height);
        const found = jsQR(image.data, image.width, image.height);
        if (!found?.data) return;
        const now = Date.now();
        const repeat = found.data === last.code && now - last.at < 4000;
        last = { code: found.data, at: now };
        if (!repeat) handler.current(found.data);
      }, 250);
    }

    start();
    return () => {
      stopped = true;
      clearInterval(timer);
      stream?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  return error ? (
    <p className="text-sm text-destructive">{error}</p>
  ) : (
    <video ref={video} muted playsInline className="aspect-video w-full rounded-2xl bg-black object-cover" />
  );
}
