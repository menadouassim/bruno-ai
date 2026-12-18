"use client";

// Same pattern as devis/_components/DevisTable.tsx: fetched once on the
// server, filtered in memory here.
import { useMemo, useState } from "react";
import { formatMontant, type FactureSummary } from "@/lib/api";

function formatDate(date: string | null): string {
  if (!date) return "—";
  return new Date(date).toLocaleDateString("fr-FR");
}

export default function FacturesTable({ initialFactures }: { initialFactures: FactureSummary[] }) {
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return initialFactures;
    return initialFactures.filter(
      (f) =>
        (f.piece_ref ?? "").toLowerCase().includes(needle) ||
        f.label.toLowerCase().includes(needle) ||
        (f.client?.label ?? "").toLowerCase().includes(needle)
    );
  }, [initialFactures, query]);

  return (
    <div className="flex flex-col gap-4">
      <input
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Rechercher par référence, libellé ou client…"
        className="w-full max-w-sm rounded border border-neutral-800 bg-neutral-900 px-3 py-2 text-sm placeholder:text-neutral-500 focus:outline-none focus:ring-1 focus:ring-neutral-600"
      />

      <div className="overflow-x-auto rounded border border-neutral-800">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-neutral-800 bg-neutral-900 text-left text-neutral-400">
              <th className="px-3 py-2 font-medium">Référence</th>
              <th className="px-3 py-2 font-medium">Libellé</th>
              <th className="px-3 py-2 font-medium">Date</th>
              <th className="px-3 py-2 font-medium">Montant</th>
              <th className="px-3 py-2 font-medium">Client (probable)</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((facture) => (
              <tr
                key={facture.id}
                className="border-b border-neutral-900 last:border-0 hover:bg-neutral-900/60"
              >
                <td className="px-3 py-2 font-mono text-neutral-200">{facture.piece_ref ?? "—"}</td>
                <td className="px-3 py-2 text-neutral-200">{facture.label}</td>
                <td className="px-3 py-2 text-neutral-400">{formatDate(facture.date)}</td>
                <td className="px-3 py-2 text-neutral-200">{formatMontant(facture.montant_cents)}</td>
                <td className="px-3 py-2">
                  {facture.client ? (
                    <span className="inline-flex items-center gap-1.5">
                      <span className="text-neutral-200">{facture.client.label}</span>
                      <span
                        title="À vérifier : identifié par correspondance de nom dans le libellé comptable, pas un identifiant exact"
                        className="rounded border border-dashed border-amber-700/60 bg-amber-950/40 px-1.5 py-0.5 text-[10px] font-medium text-amber-400"
                      >
                        À vérifier
                      </span>
                    </span>
                  ) : (
                    <span className="text-neutral-600">non identifié</span>
                  )}
                </td>
              </tr>
            ))}
            {filtered.length === 0 && (
              <tr>
                <td colSpan={5} className="px-3 py-6 text-center text-neutral-500">
                  Aucune facture ne correspond à « {query} ».
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-neutral-500">
        {filtered.length} / {initialFactures.length} factures affichées. Une facture n&apos;est
        jamais reliée à un devis précis dans ces données (les montants ne correspondent à aucun
        total de devis unique) -- seulement, et de façon probable, à un client.
      </p>
    </div>
  );
}
