import type { DownloadArtifact } from "./types";

export function triggerDownload(artifact: DownloadArtifact): void {
  const url = URL.createObjectURL(artifact.data);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = artifact.filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}
