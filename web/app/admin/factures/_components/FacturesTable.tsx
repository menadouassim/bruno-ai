"use client";

// Same pattern as devis/_components/DevisTable.tsx: fetched once on the
// server, filtered in memory here.
import { useMemo, useState } from "react";
import { formatMontant, type FactureSummary } from "@/lib/api";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ConfidenceBadge } from "@/components/confidence-badge";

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
      <Input
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Rechercher par référence, libellé ou client…"
        className="max-w-sm"
      />

      <div className="overflow-x-auto rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Référence</TableHead>
              <TableHead>Libellé</TableHead>
              <TableHead>Date</TableHead>
              <TableHead>Montant</TableHead>
              <TableHead>Client (probable)</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {filtered.map((facture) => (
              <TableRow key={facture.id}>
                <TableCell className="font-mono">{facture.piece_ref ?? "—"}</TableCell>
                <TableCell>{facture.label}</TableCell>
                <TableCell className="text-muted-foreground">{formatDate(facture.date)}</TableCell>
                <TableCell>{formatMontant(facture.montant_cents)}</TableCell>
                <TableCell>
                  {facture.client ? (
                    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
                      <span>{facture.client.label}</span>
                      <ConfidenceBadge confiance={facture.client.confiance} />
                    </span>
                  ) : (
                    <span className="text-muted-foreground">non identifié</span>
                  )}
                </TableCell>
              </TableRow>
            ))}
            {filtered.length === 0 && (
              <TableRow>
                <TableCell colSpan={5} className="py-6 text-center text-muted-foreground">
                  Aucune facture ne correspond à « {query} ».
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>

      <p className="text-xs text-muted-foreground">
        {filtered.length} / {initialFactures.length} factures affichées. Une facture n&apos;est
        jamais reliée à un devis précis dans ces données (les montants ne correspondent à aucun
        total de devis unique) -- seulement, et de façon probable, à un client.
      </p>
    </div>
  );
}
