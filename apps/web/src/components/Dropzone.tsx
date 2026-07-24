import { useRef, useState } from "react";

export function Dropzone({
  disabled,
  progress,
  onFiles,
}: {
  disabled: boolean;
  progress: number | null;
  onFiles: (files: File[]) => void;
}) {
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  function pick(files: FileList | null) {
    const list = files ? Array.from(files) : [];
    if (list.length) onFiles(list);
  }

  return (
    <div
      className={`dropzone ${dragOver ? "over" : ""} ${disabled ? "disabled" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        if (!disabled) setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragOver(false);
        if (!disabled) pick(e.dataTransfer.files);
      }}
      onClick={() => {
        if (!disabled) inputRef.current?.click();
      }}
      role="button"
      tabIndex={0}
    >
      <input
        ref={inputRef}
        type="file"
        accept="video/*"
        multiple
        hidden
        onChange={(e) => pick(e.target.files)}
      />
      {progress !== null ? (
        <>
          <p>Caricamento clip…</p>
          <progress value={progress} max={1} />
        </>
      ) : (
        <>
          <p className="drop-title">Trascina qui i video</p>
          <p className="hint">
            oppure clicca per sceglierli dal PC · 2–3 clip della stessa scena, diventeranno le
            camere del progetto
          </p>
        </>
      )}
    </div>
  );
}
