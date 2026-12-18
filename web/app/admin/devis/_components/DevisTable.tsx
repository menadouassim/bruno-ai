"use client";

// Client component: the list itself is fetched once on the server (page.tsx
// is a Server Component), but the search box needs state, so filtering
// happens here, in memory, over the already-fetched array -- no refetch.
import { useMemo, useState } from "react";
import Link from "next/link";
import { formatMontant, type DevisSummary } from "@/lib/api";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from "@/components/ui/table";

function formatDate(date: string | null): string {
  if (!date) return "—";
  return new Date(date).toLocaleDateString("fr-FR");
}

function formatTaux(pct: number | null): string {
  if (pct === null) return "—";
  return `${pct.toLocaleString("fr-FR")} %`;
}

const STATUT_LABELS: Record<string, string> = {
  signed: "Signé",
  sent: "Envoyé",
  follow_up: "Relancé",
  redo: "À refaire",
  lost: "Perdu",
  pending: "En attente",
};

function StatutBadge({ statut }: { statut: string | null }) {
  if (!statut) return <span className="text-sm text-muted-foreground">—</span>;
  const variant = statut === "signed" ? "default" : statut === "lost" ? "destructive" : "secondary";
  return <Badge variant={variant}>{STATUT_LABELS[statut] ?? statut}</Badge>;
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
      <Input
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Rechercher par client ou numéro de devis…"
        className="max-w-sm"
      />

      <div className="overflow-hidden rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Devis</TableHead>
              <TableHead>Client</TableHead>
              <TableHead>Date</TableHead>
              <TableHead>Montant</TableHead>
              <TableHead>Taux TVA</TableHead>
              <TableHead>Statut</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {filtered.map((devis) => (
              <TableRow key={devis.id}>
                <TableCell>
                  <Link
                    href={`/admin/devis/${encodeURIComponent(devis.id)}`}
                    className="font-mono text-foreground hover:underline"
                  >
                    {devis.id}
                  </Link>
                </TableCell>
                <TableCell>{devis.client}</TableCell>
                <TableCell className="text-muted-foreground">{formatDate(devis.date)}</TableCell>
                <TableCell>{formatMontant(devis.montant_cents)}</TableCell>
                <TableCell className="text-muted-foreground">{formatTaux(devis.taux_tva_pct)}</TableCell>
                <TableCell>
                  <StatutBadge statut={devis.statut} />
                </TableCell>
              </TableRow>
            ))}
            {filtered.length === 0 && (
              <TableRow>
                <TableCell colSpan={6} className="text-center text-muted-foreground">
                  Aucun devis ne correspond à « {query} ».
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>

      <p className="text-xs text-muted-foreground">
        {filtered.length} / {initialDevis.length} devis affichés.
      </p>
    </div>
  );
}
