"use client";

// Client component: the list itself is fetched once on the server (page.tsx
// is a Server Component), but the search box needs state, so filtering
// happens here, in memory, over the already-fetched array -- no refetch.
import { useMemo, useState } from "react";
import Link from "next/link";
import { formatMontant, type DevisSummary } from "@/lib/api";

function formatDate(date: string | null): string {
  if (!date) return "—";
  return new Date(date).toLocaleDateString("fr-FR");
}

function formatTaux(pct: number | null): string {
  if (pct === null) return "—";
  return `${pct.toLocaleString("fr-FR")} %`;
}

export default function DevisTable({ initialDevis }: { initialDevis: DevisSummary[] }) {
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return initialDevis;
    return initialDevis.filter(
      (devis) =>
        devis.id.toLowerCase().includes(needle) || devis.client.toLowerCase().includes(needle)
    );
  }, [initialDevis, query]);

  return (
    <div className="flex flex-col gap-4">
      <input
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Rechercher par client ou numéro de devis…"
        className="w-full max-w-sm rounded border border-neutral-800 bg-neutral-900 px-3 py-2 text-sm placeholder:text-neutral-500 focus:outline-none focus:ring-1 focus:ring-neutral-600"
      />

      <div className="overflow-x-auto rounded border border-neutral-800">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-neutral-800 bg-neutral-900 text-left text-neutral-400">
              <th className="px-3 py-2 font-medium">Devis</th>
              <th className="px-3 py-2 font-medium">Client</th>
              <th className="px-3 py-2 font-medium">Date</th>
              <th className="px-3 py-2 font-medium">Montant</th>
              <th className="px-3 py-2 font-medium">Taux TVA</th>
              <th className="px-3 py-2 font-medium">Statut</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((devis) => (
              <tr
                key={devis.id}
                className="border-b border-neutral-900 last:border-0 hover:bg-neutral-900/60"
              >
                <td className="px-3 py-2">
                  <Link
                    href={`/admin/devis/${encodeURIComponent(devis.id)}`}
                    className="font-mono text-neutral-200 hover:text-white hover:underline"
                  >
                    {devis.id}
                  </Link>
                </td>
                <td className="px-3 py-2 text-neutral-200">{devis.client}</td>
                <td className="px-3 py-2 text-neutral-400">{formatDate(devis.date)}</td>
                <td className="px-3 py-2 text-neutral-200">{formatMontant(devis.montant_cents)}</td>
                <td className="px-3 py-2 text-neutral-400">{formatTaux(devis.taux_tva_pct)}</td>
                <td className="px-3 py-2 text-neutral-400">{devis.statut ?? "—"}</td>
              </tr>
            ))}
            {filtered.length === 0 && (
              <tr>
                <td colSpan={6} className="px-3 py-6 text-center text-neutral-500">
                  Aucun devis ne correspond à « {query} ».
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-neutral-500">
        {filtered.length} / {initialDevis.length} devis affichés.
      </p>
    </div>
  );
}
