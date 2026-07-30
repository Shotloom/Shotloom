import type { Camera } from "../../../../packages/shared/typescript/project";
import { Dropzone } from "./Dropzone";

export function MediaBin({
  cameras,
  busy,
  uploadProgress,
  onUpload,
}: {
  cameras: Camera[];
  busy: boolean;
  uploadProgress: number | null;
  onUpload: (files: File[]) => void;
}) {
  return (
    <div className="media-bin media-bin-inner">
      <h2>Clip progetto</h2>
      {cameras.length === 0 ? (
        <div className="empty">
          <p>Nessuna clip nel progetto.</p>
          <p className="hint">
            Servono 2–3 video della <b>stessa scena</b> ripresi da angolazioni diverse.
          </p>
        </div>
      ) : (
        <ul className="cam-list">
          {cameras.map((c) => (
            <li key={c.id}>
              <span className={`cam-dot cam-${c.id}`} />
              <div className="cam-info">
                <b>{c.label || c.id}</b>
                <small>
                  {c.id}
                  {c.role === "ref" ? " · riferimento" : ""}
                </small>
              </div>
            </li>
          ))}
        </ul>
      )}
      <Dropzone disabled={busy} progress={uploadProgress} onFiles={onUpload} />
      <small className="hint">
        Le clip vengono copiate nella cartella del progetto e convertite in proxy veloci: i file
        originali restano dove sono.
      </small>
    </div>
  );
}
