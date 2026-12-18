import { Suspense } from "react";
import { notFound } from "next/navigation";
import Link from "next/link";
import {
  ApiError,
  getDevis,
  getDevisGraph,
  formatMontant,
  type DevisLien,
} from "@/lib/api";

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

function ConfidenceBadge({ confiance }: { confiance: "certain" | "a_verifier" }) {
  if (confiance === "certain") {
    return (
      <span className="inline-block rounded-full border border-emerald-700 bg-emerald-900/50 px-2 py-0.5 text-xs font-medium text-emerald-300">
        Certain
      </span>
    );
  }
  return (
    <span className="inline-block rounded-full border border-dashed border-amber-600 bg-amber-900/30 px-2 py-0.5 text-xs font-medium text-amber-300">
      À vérifier
    </span>
  );
}

function LienCard({ lien }: { lien: DevisLien }) {
  return (
    <li className="rounded border border-neutral-800 bg-neutral-900/60 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium text-neutral-100">
          {RELATION_LABELS[lien.relation] ?? lien.relation}
        </span>
        <ConfidenceBadge confiance={lien.confiance} />
      </div>
      {lien.element_lie && (
        <p className="mt-1 text-sm text-neutral-200">
          {TYPE_LABELS[lien.element_lie.type] ?? lien.element_lie.type} : {lien.element_lie.label}
        </p>
      )}
      {lien.via && (
        <p className="mt-1 text-xs italic text-neutral-500">
          via {TYPE_LABELS[lien.via.type] ?? lien.via.type} : {lien.via.label} — fait de second
          niveau, pas un lien direct du devis
        </p>
      )}
      {lien.note && <p className="mt-2 text-sm text-neutral-300">{lien.note}</p>}
      <p className="mt-2 text-xs text-neutral-500">source : {lien.source}</p>
    </li>
  );
}

async function DevisDetailContent({ id }: { id: string }) {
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
        <Link href="/admin/devis" className="text-sm text-neutral-400 hover:text-white">
          ← Tous les devis
        </Link>
      </div>

      <div className="rounded border border-neutral-800 bg-neutral-900/60 p-4">
        <div className="flex flex-wrap items-baseline gap-3">
          <h1 className="text-lg font-semibold text-neutral-100">{devis.id}</h1>
          <span className="text-neutral-300">{client}</span>
          {statut && (
            <span className="rounded-full border border-neutral-700 bg-neutral-800 px-2 py-0.5 text-xs text-neutral-300">
              {statut}
            </span>
          )}
        </div>
        <dl className="mt-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
          <div>
            <dt className="text-neutral-500">Date</dt>
            <dd className="text-neutral-200">{date ? new Date(date).toLocaleDateString("fr-FR") : "—"}</dd>
          </div>
          <div>
            <dt className="text-neutral-500">Montant</dt>
            <dd className="text-neutral-200">{formatMontant(montantCents)}</dd>
          </div>
          <div>
            <dt className="text-neutral-500">Taux TVA</dt>
            <dd className="text-neutral-200">
              {tauxTva === null ? "—" : `${tauxTva.toLocaleString("fr-FR")} %`}
            </dd>
          </div>
          <div>
            <dt className="text-neutral-500">Source</dt>
            <dd className="truncate text-neutral-400" title={devis.source}>
              {devis.source}
            </dd>
          </div>
        </dl>
      </div>

      <section>
        <h2 className="text-base font-semibold text-neutral-100">
          Pourquoi ce taux de TVA et ces produits ?
        </h2>
        <p className="mt-1 text-sm text-neutral-500">
          Chaque lien ci-dessous explique une donnée du devis : sa règle, son produit, sa source.
        </p>
        {liens.length === 0 ? (
          <p className="mt-3 text-sm text-neutral-500">Aucun lien connu pour ce devis.</p>
        ) : (
          <ul className="mt-3 flex flex-col gap-2">
            {liens.map((lien, i) => (
              <LienCard key={i} lien={lien} />
            ))}
          </ul>
        )}
      </section>

      <section>
        <h2 className="text-base font-semibold text-neutral-100">Données brutes</h2>
        {otherFields.length === 0 ? (
          <p className="mt-3 text-sm text-neutral-500">Aucune autre donnée pour ce devis.</p>
        ) : (
          <dl className="mt-3 grid grid-cols-1 gap-x-6 gap-y-3 rounded border border-neutral-800 bg-neutral-900/60 p-4 sm:grid-cols-2">
            {otherFields.map(([key, value]) => (
              <div key={key}>
                <dt className="text-sm text-neutral-500">{humanizeKey(key)}</dt>
                <dd className="text-sm text-neutral-200">{formatFieldValue(key, value)}</dd>
              </div>
            ))}
          </dl>
        )}
      </section>
    </div>
  );
}

export default async function DevisDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return (
    <Suspense fallback={<p className="text-sm text-neutral-500">Chargement du devis…</p>}>
      <DevisDetailContent id={id} />
    </Suspense>
  );
}
