"use client";

import { useState, FormEvent } from "react";
import { ask, ApiError, type AskFait } from "@/lib/api";

type Entry = {
  id: number;
  question: string;
} & (
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "empty"; reponse: string }
  | { status: "answered"; reponse: string; faits: AskFait[] }
);

function FactBadge({ confiance }: { confiance: string }) {
  if (confiance === "certain") {
    return (
      <span className="inline-block rounded px-1.5 py-0.5 text-[11px] font-medium bg-emerald-900/50 text-emerald-300 border border-emerald-700">
        certain
      </span>
    );
  }
  if (confiance === "a_verifier") {
    return (
      <span className="inline-block rounded px-1.5 py-0.5 text-[11px] font-medium bg-amber-900/40 text-amber-300 border border-dashed border-amber-600">
        à vérifier
      </span>
    );
  }
  return (
    <span className="inline-block rounded px-1.5 py-0.5 text-[11px] font-medium bg-neutral-800 text-neutral-300 border border-neutral-600">
      {confiance}
    </span>
  );
}

function FactsList({ faits }: { faits: AskFait[] }) {
  const [open, setOpen] = useState(true);
  return (
    <div className="mt-3 border-t border-neutral-800 pt-2">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="text-xs text-neutral-400 hover:text-neutral-200"
      >
        {open ? "▾" : "▸"} {faits.length} fait{faits.length > 1 ? "s" : ""} utilisé
        {faits.length > 1 ? "s" : ""}
      </button>
      {open && (
        <ol className="mt-2 flex flex-col gap-2">
          {faits.map((fait, i) => (
            <li
              key={i}
              className="text-xs rounded border border-neutral-800 bg-neutral-900/60 p-2"
            >
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-neutral-500 font-mono">[{i + 1}]</span>
                <span className="text-neutral-200">
                  {fait.sujet} <span className="text-neutral-500">-[{fait.relation}]-&gt;</span>{" "}
                  {fait.element ?? "?"}
                </span>
                <FactBadge confiance={fait.confiance} />
              </div>
              <div className="mt-1 text-neutral-500">
                source : {fait.source}
                {fait.note ? ` — ${fait.note}` : ""}
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

export default function AssistantPage() {
  const [entries, setEntries] = useState<Entry[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const question = input.trim();
    if (!question || busy) return;

    const id = Date.now();
    setEntries((prev) => [...prev, { id, question, status: "loading" }]);
    setInput("");
    setBusy(true);

    try {
      const result = await ask(question);
      setEntries((prev) =>
        prev.map((entry) =>
          entry.id === id
            ? result.faits_utilises.length > 0
              ? { id, question, status: "answered", reponse: result.reponse, faits: result.faits_utilises }
              : { id, question, status: "empty", reponse: result.reponse }
            : entry
        )
      );
    } catch (err) {
      const message =
        err instanceof ApiError
          ? `Erreur ${err.status} : ${err.message}`
          : "Impossible de contacter le serveur. Vérifiez que l'API est démarrée.";
      setEntries((prev) =>
        prev.map((entry) => (entry.id === id ? { id, question, status: "error", message } : entry))
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-4">
      <h1 className="text-lg font-semibold">Assistant</h1>
      <p className="text-sm text-neutral-400">
        Posez une question en français sur un client, un devis ou un produit. Utilisez un nom
        réel, un identifiant de devis ou une référence produit. Les questions globales sur
        l&apos;ensemble des données (&laquo; quel client a payé le plus ? &raquo;, &laquo; combien
        de clients ? &raquo;, &laquo; quel est le devis le plus cher ? &raquo;) sont aussi
        prises en charge, par calcul direct plutôt que par le modèle.
      </p>

      <div className="flex flex-col gap-3">
        {entries.length === 0 && (
          <div className="rounded border border-dashed border-neutral-800 p-4 text-sm text-neutral-500">
            Aucune question posée pour le moment.
          </div>
        )}

        {entries.map((entry) => (
          <div key={entry.id} className="flex flex-col gap-2">
            <div className="self-end max-w-[85%] rounded-lg bg-neutral-800 px-3 py-2 text-sm text-neutral-100">
              {entry.question}
            </div>

            {entry.status === "loading" && (
              <div className="self-start max-w-[85%] rounded-lg border border-neutral-800 bg-neutral-900 px-3 py-2 text-sm text-neutral-400">
                <span className="inline-block animate-pulse">Recherche en cours…</span>
              </div>
            )}

            {entry.status === "error" && (
              <div className="self-start max-w-[85%] rounded-lg border border-red-800 bg-red-950/40 px-3 py-2 text-sm text-red-300">
                {entry.message}
              </div>
            )}

            {entry.status === "empty" && (
              <div className="self-start max-w-[85%] rounded-lg border border-dashed border-neutral-700 bg-neutral-900/40 px-3 py-2 text-sm text-neutral-400">
                <div className="mb-1 text-[11px] uppercase tracking-wide text-neutral-500">
                  Rien trouvé dans le graphe
                </div>
                {entry.reponse}
              </div>
            )}

            {entry.status === "answered" && (
              <div className="self-start max-w-[85%] rounded-lg border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm text-neutral-100">
                <p className="whitespace-pre-wrap">{entry.reponse}</p>
                <FactsList faits={entry.faits} />
              </div>
            )}
          </div>
        ))}
      </div>

      <form onSubmit={handleSubmit} className="sticky bottom-4 flex gap-2 pt-2">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ex: Pourquoi le devis D2026-001 est-il éligible au taux de TVA réduit ?"
          disabled={busy}
          className="flex-1 rounded border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm text-neutral-100 placeholder:text-neutral-600 disabled:opacity-60"
        />
        <button
          type="submit"
          disabled={busy || !input.trim()}
          className="rounded bg-neutral-100 px-4 py-2 text-sm font-medium text-neutral-900 disabled:opacity-40"
        >
          {busy ? "…" : "Envoyer"}
        </button>
      </form>
    </div>
  );
}
