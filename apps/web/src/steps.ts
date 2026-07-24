export type StepId = "import" | "analyze" | "edit" | "export";

export interface Step {
  id: StepId;
  label: string;
  hint: string;
  state: "done" | "current" | "todo";
}

const ORDER: { id: StepId; label: string; hint: string }[] = [
  { id: "import", label: "Importa", hint: "Aggiungi 2–3 clip della stessa scena" },
  { id: "analyze", label: "Analizza", hint: "Sync audio, trascrizione e scoring AI" },
  { id: "edit", label: "Monta", hint: "Rough cut AI + le tue correzioni" },
  { id: "export", label: "Esporta", hint: "MP4 pronto per la piattaforma" },
];

export interface StepFlags {
  cameras: number;
  analyzed: boolean;
  timeline: boolean;
  exported: boolean;
}

/** Stepper guidato: primo step non completato = "current". */
export function computeSteps(flags: StepFlags): Step[] {
  const done: Record<StepId, boolean> = {
    import: flags.cameras >= 2,
    analyze: flags.analyzed,
    edit: flags.timeline,
    export: flags.exported,
  };
  const firstTodo = ORDER.findIndex((s) => !done[s.id]);
  return ORDER.map((s, i) => ({
    ...s,
    state: done[s.id] ? "done" : i === firstTodo ? "current" : "todo",
  }));
}
