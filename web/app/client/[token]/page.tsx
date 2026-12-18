import { Suspense } from "react";
import { TriangleAlert } from "lucide-react";
import {
  ApiError,
  getDevisForClient,
  formatMontant,
  type DevisLien,
  type ClientDevisView,
} from "@/lib/api";
import { ConfidenceBadge } from "@/components/confidence-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { AccepterDevis } from "./accept-devis";

// Same relations as the admin devis page (web/app/admin/devis/[id]/page.tsx)
// can return, worded here for Bruno's actual clients rather than developers:
// plain, reassuring French instead of the raw relation constant.
const RELATION_LABELS: Record<string, string> = {
  SOUMIS_A_LA_REGLE: "Votre taux de TVA s'explique par cette règle",
  CONTIENT_PROBABLEMENT: "Ce devis contient probablement ce produit",
  CONCERNE: "Ce devis est rattaché à",
};

const TYPE_LABELS: Record<string, string> = {
  ProduitCatalogue: "Produit du catalogue",
  Client: "Client",
  RegleTva: "Règle de TVA",
};

const STATUT_LABELS: Record<string, string> = {
  signed: "Signé",
  sent: "Envoyé",
  follow_up: "Relancé",
  redo: "À refaire",
  lost: "Perdu",
  pending: "En attente",
};

const RELATION_ORDER = ["SOUMIS_A_LA_REGLE", "CONTIENT_PROBABLEMENT", "CONCERNE"];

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
    <li className="rounded-lg border bg-background/40 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium">{RELATION_LABELS[lien.relation] ?? lien.relation}</span>
        <ConfidenceBadge confiance={lien.confiance} />
      </div>
      {lien.element_lie && (
        <p className="mt-1 text-sm text-foreground/90">
          {TYPE_LABELS[lien.element_lie.type] ?? lien.element_lie.type} : {lien.element_lie.label}
        </p>
      )}
      {lien.via && (
        <p className="mt-1 text-xs italic text-muted-foreground">
          Déduit à partir de : {TYPE_LABELS[lien.via.type] ?? lien.via.type} : {lien.via.label}
        </p>
      )}
      {lien.note && <p className="mt-2 text-sm text-muted-foreground">{lien.note}</p>}
    </li>
  );
}

function LienInvalide() {
  return (
    <div className="flex flex-1 items-start">
      <Card className="w-full">
        <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
          <div className="flex size-10 items-center justify-center rounded-full bg-destructive/10 text-destructive">
            <TriangleAlert className="size-5" />
          </div>
          <p className="text-base font-medium">Ce lien n&apos;est plus valide</p>
          <p className="max-w-sm text-sm text-muted-foreground">
            Il a peut-être expiré ou été mal recopié. Contactez Ateliers Michel pour recevoir un
            nouveau lien vers votre devis.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}

function resolve(data: Record<string, unknown>, ...keys: string[]): unknown {
  for (const key of keys) {
    if (data[key] !== undefined && data[key] !== null) return data[key];
  }
  return null;
}

async function ClientDevisContent({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = await params;

  let vue: ClientDevisView;
  try {
    vue = await getDevisForClient(token);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      return <LienInvalide />;
    }
    throw error;
  }

  const { data } = vue;
  const ville = resolve(data, "city", "ville") as string | null;
  const date = resolve(data, "date") as string | null;
  const description = resolve(data, "description") as string | null;
  const montantCents = resolve(data, "amount_cents", "total_ttc_centimes") as number | null;
  const tauxTva = resolve(data, "vat_rate_pct", "taux_tva_pct") as number | null;
  const statut = resolve(data, "status") as string | null;
  const attestationTva = resolve(data, "attestation_tva");

  const liens = sortLiens(vue.liens);

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-lg font-semibold">Votre devis {vue.devis_id}</h1>
        <p className="text-sm text-muted-foreground">
          Voici le détail de votre devis et les éléments qui expliquent son contenu.
        </p>
      </div>

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle>Résumé</CardTitle>
            {statut && <Badge variant="secondary">{STATUT_LABELS[statut] ?? statut}</Badge>}
          </div>
        </CardHeader>
        <CardContent>
          <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-muted-foreground">Date</dt>
              <dd className="mt-0.5">{date ? new Date(date).toLocaleDateString("fr-FR") : "—"}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Ville</dt>
              <dd className="mt-0.5">{ville ?? "—"}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Montant</dt>
              <dd className="mt-0.5 font-medium">{formatMontant(montantCents)}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Taux de TVA</dt>
              <dd className="mt-0.5">{tauxTva === null ? "—" : `${tauxTva.toLocaleString("fr-FR")} %`}</dd>
            </div>
            {attestationTva !== null && (
              <div>
                <dt className="text-muted-foreground">Attestation TVA</dt>
                <dd className="mt-0.5">{attestationTva ? "Oui" : "Non"}</dd>
              </div>
            )}
          </dl>
          {description && (
            <>
              <Separator className="my-4" />
              <div>
                <dt className="text-sm text-muted-foreground">Description</dt>
                <dd className="mt-1 text-sm">{description}</dd>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Pourquoi ce taux de TVA ?</CardTitle>
          <p className="text-sm text-muted-foreground">
            Chaque élément ci-dessous explique une donnée de votre devis : la règle appliquée, le
            produit concerné, et sa source.
          </p>
        </CardHeader>
        <CardContent>
          {liens.length === 0 ? (
            <p className="text-sm text-muted-foreground">Aucune explication disponible pour ce devis.</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {liens.map((lien, i) => (
                <LienCard key={i} lien={lien} />
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Vos factures</CardTitle>
          <p className="text-sm text-muted-foreground">
            Les factures enregistrées pour vous -- elles ne correspondent pas nécessairement à ce
            devis précis.
          </p>
        </CardHeader>
        <CardContent>
          {vue.factures.length === 0 ? (
            <p className="text-sm text-muted-foreground">Aucune facture enregistrée pour le moment.</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {vue.factures.map((facture, i) => (
                <li
                  key={i}
                  className="flex items-center justify-between rounded-lg border bg-background/40 px-3 py-2 text-sm"
                >
                  <span>{facture.date ? new Date(facture.date).toLocaleDateString("fr-FR") : "—"}</span>
                  <span className="font-medium">{formatMontant(facture.montant_cents)}</span>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Acceptation</CardTitle>
        </CardHeader>
        <CardContent>
          <AccepterDevis
            token={token}
            initialAccepte={vue.deja_accepte}
            initialAccepteLe={vue.accepte_le}
          />
        </CardContent>
      </Card>
    </div>
  );
}

function ClientDevisSkeleton() {
  return (
    <div className="flex flex-col gap-6">
      <Skeleton className="h-5 w-40" />
      <Skeleton className="h-36 w-full" />
      <Skeleton className="h-48 w-full" />
    </div>
  );
}

export default function ClientDevisPage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  return (
    <Suspense fallback={<ClientDevisSkeleton />}>
      <ClientDevisContent params={params} />
    </Suspense>
  );
}
