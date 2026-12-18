import { Suspense } from "react";
import { notFound } from "next/navigation";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import {
  ApiError,
  getDevis,
  getDevisGraph,
  formatMontant,
  type DevisLien,
} from "@/lib/api";
import { ConfidenceBadge } from "@/components/confidence-badge";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";

// Fields already shown in the summary header above, or purely internal
// (row/file bookkeeping) -- skipped here so the raw-data table doesn't
// repeat them. Everything else present on the devis is rendered generically,
// since the two source schemas (devis_2026.json vs anciens_devis.json) use
// different field names and neither has all of the other's fields.
const SUMMARY_OR_INTERNAL_FIELDS = new Set([
  "quote_id",
  "raw_id",
  "numero_devis",
  "client",
  "client_key",
  "date",
  "status",
  "raw_status",
  "vat_rate_pct",
  "taux_tva_pct",
  "amount_cents",
  "total_ttc_centimes",
  "source_file",
  "fichier_source",
  "source_row",
]);

const FIELD_LABELS: Record<string, string> = {
  city: "Ville",
  ville: "Ville",
  description: "Description",
  amount_basis: "Base du montant",
  follow_up: "Relance",
  note: "Note",
  issues: "Anomalies détectées",
  total_ht_centimes: "Total HT",
  montant_tva_centimes: "Montant TVA",
  attestation_tva: "Attestation TVA",
};

function humanizeKey(key: string): string {
  return FIELD_LABELS[key] ?? key.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

function formatFieldValue(key: string, value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "Oui" : "Non";
  if ((key.endsWith("_cents") || key.endsWith("_centimes")) && typeof value === "number") {
    return formatMontant(value);
  }
  if (Array.isArray(value)) {
    return value.length === 0 ? "—" : value.map((v) => String(v)).join(", ");
  }
  return String(value);
}

const STATUT_LABELS: Record<string, string> = {
  signed: "Signé",
  sent: "Envoyé",
  follow_up: "Relancé",
  redo: "À refaire",
  lost: "Perdu",
  pending: "En attente",
};

// Only translated for relations actually returned by GET /devis/{id}/graph
// (CONTIENT_PROBABLEMENT, CONCERNE, and now SOUMIS_A_LA_REGLE as a
// second-hop fact via the matched product -- all verified against the live
// API) -- anything else falls back to the raw constant rather than a
// guessed label.
const RELATION_LABELS: Record<string, string> = {
  CONTIENT_PROBABLEMENT: "Contient probablement",
  CONCERNE: "Concerne",
  SOUMIS_A_LA_REGLE: "Soumis à la règle",
};

const TYPE_LABELS: Record<string, string> = {
  ProduitCatalogue: "Produit du catalogue",
  Client: "Client",
  RegleTva: "Règle de TVA",
};

// The TVA rule (reached via the matched product, a second hop) is the
// headline payoff of this view -- shown first, then the product match
// itself, then everything else (e.g. the client link).
const RELATION_ORDER = ["SOUMIS_A_LA_REGLE", "CONTIENT_PROBABLEMENT"];

function sortLiens(liens: DevisLien[]): DevisLien[] {
  return [...liens].sort((a, b) => {
    const rank = (relation: string) => {
      const index = RELATION_ORDER.indexOf(relation);
      return index === -1 ? RELATION_ORDER.length : index;
    };
    return rank(a.relation) - rank(b.relation);
  });
}

function LienCard({ lien }: { lien: DevisLien }) {
  return (
    <Card size="sm">
      <CardContent className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-medium">
            {RELATION_LABELS[lien.relation] ?? lien.relation}
          </span>
          <ConfidenceBadge confiance={lien.confiance} />
        </div>
        {lien.element_lie && (
          <p className="text-sm text-foreground/90">
            {TYPE_LABELS[lien.element_lie.type] ?? lien.element_lie.type} : {lien.element_lie.label}
          </p>
        )}
        {lien.via && (
          <p className="border-l-2 border-border pl-2 text-xs italic text-muted-foreground">
            via {TYPE_LABELS[lien.via.type] ?? lien.via.type} : {lien.via.label} — fait de second
            niveau, pas un lien direct du devis
          </p>
        )}
        {lien.note && <p className="text-sm text-muted-foreground">{lien.note}</p>}
        <p className="text-xs text-muted-foreground">source : {lien.source}</p>
      </CardContent>
    </Card>
  );
}

async function DevisDetailContent({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;

  let devis;
  let graph;
  try {
    [devis, graph] = await Promise.all([getDevis(id), getDevisGraph(id)]);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      notFound();
    }
    throw error;
  }

  const data = devis.data;
  const client = typeof data.client === "string" ? data.client : devis.id;
  const date = typeof data.date === "string" ? data.date : null;
  const montantCents =
    typeof data.amount_cents === "number"
      ? data.amount_cents
      : typeof data.total_ttc_centimes === "number"
        ? data.total_ttc_centimes
        : null;
  const tauxTva =
    typeof data.vat_rate_pct === "number"
      ? data.vat_rate_pct
      : typeof data.taux_tva_pct === "number"
        ? data.taux_tva_pct
        : null;
  const statut = typeof data.status === "string" ? data.status : null;

  const otherFields = Object.entries(data).filter(
    ([key, value]) => !SUMMARY_OR_INTERNAL_FIELDS.has(key) && !(Array.isArray(value) && value.length === 0)
  );

  const liens = sortLiens(graph.liens);

  return (
    <div className="flex flex-col gap-6">
      <div>
        <Link
          href="/admin/devis"
          className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="size-4" />
          Tous les devis
        </Link>
      </div>

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-baseline gap-3">
            <CardTitle className="text-lg">{devis.id}</CardTitle>
            <span className="text-foreground/80">{client}</span>
            {statut && <Badge variant="secondary">{STATUT_LABELS[statut] ?? statut}</Badge>}
          </div>
        </CardHeader>
        <CardContent>
          <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
            <div>
              <dt className="text-muted-foreground">Date</dt>
              <dd>{date ? new Date(date).toLocaleDateString("fr-FR") : "—"}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Montant</dt>
              <dd>{formatMontant(montantCents)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Taux TVA</dt>
              <dd>{tauxTva === null ? "—" : `${tauxTva.toLocaleString("fr-FR")} %`}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Source</dt>
              <dd className="truncate" title={devis.source}>
                {devis.source}
              </dd>
            </div>
          </dl>
        </CardContent>
      </Card>

      <section className="flex flex-col gap-3">
        <div>
          <h2 className="text-base font-semibold">Pourquoi ce taux de TVA et ces produits ?</h2>
          <p className="text-sm text-muted-foreground">
            Chaque lien ci-dessous explique une donnée du devis : sa règle, son produit, sa source.
          </p>
        </div>
        {liens.length === 0 ? (
          <p className="text-sm text-muted-foreground">Aucun lien connu pour ce devis.</p>
        ) : (
          <div className="flex flex-col gap-2">
            {liens.map((lien, i) => (
              <LienCard key={i} lien={lien} />
            ))}
          </div>
        )}
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="text-base font-semibold">Données brutes</h2>
        {otherFields.length === 0 ? (
          <p className="text-sm text-muted-foreground">Aucune autre donnée pour ce devis.</p>
        ) : (
          <Card>
            <CardContent>
              <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
                {otherFields.map(([key, value]) => (
                  <div key={key}>
                    <dt className="text-sm text-muted-foreground">{humanizeKey(key)}</dt>
                    <dd className="text-sm">{formatFieldValue(key, value)}</dd>
                  </div>
                ))}
              </dl>
            </CardContent>
          </Card>
        )}
      </section>
    </div>
  );
}

function DevisDetailSkeleton() {
  return (
    <div className="flex flex-col gap-6">
      <Skeleton className="h-4 w-28" />
      <Skeleton className="h-28 w-full" />
      <Skeleton className="h-40 w-full" />
    </div>
  );
}

export default function DevisDetailPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<DevisDetailSkeleton />}>
      <DevisDetailContent params={params} />
    </Suspense>
  );
}
