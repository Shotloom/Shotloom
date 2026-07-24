import type { Camera } from "../../../../packages/shared/typescript/project";
import type { Clip } from "../../../../packages/shared/typescript/timeline";

export function Inspector({
  clip,
  cameras,
  onSwap,
  onLock,
}: {
  clip: Clip | null;
  cameras: Camera[];
  onSwap: (camId: string) => void;
  onLock: (locked: boolean) => void;
}) {
  if (!clip) {
    return (
      <div className="inspector">
        <h2>Clip</h2>
        <div className="empty">
          <p className="hint">Seleziona una clip nella timeline per vedere dettagli e controlli.</p>
        </div>
      </div>
    );
  }
  const dur = clip.src_out_ms - clip.src_in_ms;
  return (
    <div className="inspector">
      <h2>Clip selezionata</h2>
      <div className="field">
        <label>Camera</label>
        <select value={clip.camera_id} onChange={(e) => onSwap(e.target.value)}>
          {cameras.map((c) => (
            <option key={c.id} value={c.id}>
              {c.id} — {c.label}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label>
          <input
            type="checkbox"
            checked={clip.meta?.user_locked ?? false}
            onChange={(e) => onLock(e.target.checked)}
          />{" "}
          Blocca (l'AI non la sovrascrive)
        </label>
      </div>
      <dl className="kv">
        <dt>sorgente</dt>
        <dd>
          {clip.src_in_ms} → {clip.src_out_ms} ms
        </dd>
        <dt>durata</dt>
        <dd>{Math.round(dur / 100) / 10}s</dd>
        <dt>timeline</dt>
        <dd>
          {clip.timeline_in_ms} → {clip.timeline_out_ms} ms
        </dd>
      </dl>
      {clip.meta?.reason && (
        <div className="reason">
          <small className="hint">perché l'AI ha scelto questa cam</small>
          <p>{clip.meta.reason}</p>
        </div>
      )}
    </div>
  );
}
