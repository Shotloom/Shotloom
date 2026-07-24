export function Preview({
  url,
  vertical,
  platform,
  hasCameras,
}: {
  url: string | null;
  vertical: boolean;
  platform: string;
  hasCameras: boolean;
}) {
  return (
    <div className="preview-wrap">
      <div className={`preview-box ${vertical ? "vertical" : ""}`}>
        {url ? (
          <video key={url} controls src={url} />
        ) : (
          <div className="empty">
            {hasCameras ? (
              <p>Proxy in preparazione o mancante…</p>
            ) : (
              <>
                <p className="empty-title">Niente da mostrare (ancora)</p>
                <p className="hint">Importa le clip dalla colonna a sinistra per vedere l'anteprima.</p>
              </>
            )}
          </div>
        )}
      </div>
      <div className="preview-caption">
        anteprima proxy · formato {vertical ? "9:16" : "16:9"} ({platform})
      </div>
    </div>
  );
}
