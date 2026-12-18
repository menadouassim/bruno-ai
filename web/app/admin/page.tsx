import Link from "next/link";
import { Suspense } from "react";
import {
  Users, FileText, Receipt, TrendingUp, Crown, Trophy,
  ClipboardList, Hammer, Receipt as ReceiptIcon,
} from "lucide-react";
import { getAdminStats, getAdminPipeline, formatMontant, type PipelineCard } from "@/lib/api";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { ConfidenceBadge } from "@/components/confidence-badge";

// Real pipeline stages (left to right, the happy path) vs. terminal/
// exception columns vs. the one bucket that isn't a stage at all -- a
// missing status in the source spreadsheet. Styled distinctly so "no data"
// never reads as "a stage of the process".
const EXCEPTION_STATUSES = new Set(["lost", "redo"]);

function SignalIcon({
  active,
  icon: Icon,
  label,
}: {
  active: boolean;
  icon: React.ElementType;
  label: string;
}) {
  return (
    <Tooltip>
      <TooltipTrigger>
        <Icon className={`size-3.5 ${active ? "text-foreground" : "text-border"}`} />
      </TooltipTrigger>
      <TooltipContent>{label} {active ? "" : "(aucune trace chez ce client)"}</TooltipContent>
    </Tooltip>
  );
}

function PipelineCardView({ devis }: { devis: PipelineCard }) {
  return (
    <Link
      href={`/admin/devis/${encodeURIComponent(devis.id)}`}
      className="flex flex-col gap-1.5 rounded-lg border bg-card p-3 text-sm transition-colors hover:border-foreground/30"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-xs text-muted-foreground">{devis.id}</span>
        <span className="font-medium">{formatMontant(devis.montant_cents)}</span>
      </div>
      <div className="truncate">{devis.client}</div>
      <div className="flex items-center gap-2 pt-1">
        <SignalIcon active={devis.a_une_note_visite} icon={ClipboardList} label="Notes de visite" />
        <SignalIcon active={devis.a_un_chantier} icon={Hammer} label="Chantier/pose" />
        <SignalIcon active={devis.a_une_facture} icon={ReceiptIcon} label="Facture(s)" />
      </div>
    </Link>
  );
}

async function Pipeline() {
  const { colonnes } = await getAdminPipeline();
  return (
    <div className="flex flex-col gap-3">
      <div>
        <h2 className="text-base font-semibold">Pipeline des devis</h2>
        <p className="text-sm text-muted-foreground">
          Où en est chaque devis, avec des indices (notes de visite, chantier, facture) qui
          viennent du client, pas forcément de ce devis précis.
        </p>
      </div>
      <div className="flex gap-4 overflow-x-auto pb-2">
        {colonnes
          .filter((col) => col.devis.length > 0 || col.statut !== "autre")
          .map((col) => (
            <div key={col.statut ?? "null"} className="flex w-64 shrink-0 flex-col gap-2">
              <div
                className={`flex items-center justify-between rounded-lg px-2 py-1.5 text-xs font-medium ${
                  col.statut === null
                    ? "border border-dashed text-muted-foreground"
                    : EXCEPTION_STATUSES.has(col.statut)
                    ? "bg-muted text-muted-foreground"
                    : "bg-secondary text-secondary-foreground"
                }`}
              >
                <span>{col.titre}</span>
                <span>{col.devis.length}</span>
              </div>
              <div className="flex flex-col gap-2">
                {col.devis.map((devis) => (
                  <PipelineCardView key={devis.id} devis={devis} />
                ))}
                {col.devis.length === 0 && (
                  <p className="px-2 text-xs text-muted-foreground">Aucun</p>
                )}
              </div>
            </div>
          ))}
      </div>
    </div>
  );
}

function StatCard({
  icon: Icon,
  label,
  value,
  sub,
}: {
  icon: React.ElementType;
  label: string;
  value: string;
  sub?: React.ReactNode;
}) {
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardDescription>{label}</CardDescription>
        <Icon className="size-4 text-muted-foreground" />
      </CardHeader>
      <CardContent>
        <div className="text-2xl font-semibold tracking-tight">{value}</div>
        {sub && <div className="mt-1 text-xs text-muted-foreground">{sub}</div>}
      </CardContent>
    </Card>
  );
}

async function Overview() {
  const stats = await getAdminStats();
  return (
    <div className="flex flex-col gap-6">
      {stats.avertissement_securite && (
        <Card className="border-destructive/40 bg-destructive/5">
          <CardContent className="py-3 text-sm text-destructive">
            {stats.avertissement_securite}
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard icon={Users} label="Clients" value={String(stats.nombre_clients)} />
        <StatCard
          icon={FileText}
          label="Devis"
          value={String(stats.nombre_devis)}
          sub={`${stats.devis_signes} signés · ${stats.devis_statut_inconnu} statut inconnu`}
        />
        <StatCard
          icon={Receipt}
          label="Factures"
          value={String(stats.nombre_factures)}
        />
        <StatCard
          icon={TrendingUp}
          label="Chiffre d'affaires"
          value={formatMontant(stats.montant_total_facture_cents)}
          sub="Somme de toutes les factures"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {stats.client_paie_plus && (
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Crown className="size-4 text-primary" />
                Client qui a le plus payé
              </CardTitle>
              <CardDescription className="flex items-center gap-2 pt-1">
                <ConfidenceBadge confiance={stats.client_paie_plus.confiance} />
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="text-lg font-medium">{stats.client_paie_plus.label}</div>
              <div className="text-sm text-muted-foreground">
                {formatMontant(stats.client_paie_plus.montant_cents)} facturés
              </div>
            </CardContent>
          </Card>
        )}

        {stats.client_plus_devis && (
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Trophy className="size-4 text-primary" />
                Client avec le plus de devis
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-lg font-medium">{stats.client_plus_devis.label}</div>
              <div className="text-sm text-muted-foreground">
                {stats.client_plus_devis.nombre_devis} devis
              </div>
            </CardContent>
          </Card>
        )}

        {stats.devis_plus_cher && (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Devis le plus cher</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-lg font-medium">{stats.devis_plus_cher.id}</div>
              <div className="text-sm text-muted-foreground">
                {stats.devis_plus_cher.label} · {formatMontant(stats.devis_plus_cher.montant_cents)}
              </div>
            </CardContent>
          </Card>
        )}

        {stats.facture_plus_grosse && (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Facture la plus importante</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-lg font-medium">{stats.facture_plus_grosse.piece_ref}</div>
              <div className="text-sm text-muted-foreground">
                {stats.facture_plus_grosse.label} ·{" "}
                {formatMontant(stats.facture_plus_grosse.montant_cents)}
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}

export default function AdminOverviewPage() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Vue d&apos;ensemble</h1>
        <p className="text-sm text-muted-foreground">
          Chiffres réels calculés sur le graphe -- jamais une estimation.
        </p>
      </div>
      <Suspense fallback={<p className="text-sm text-muted-foreground">Chargement…</p>}>
        <Overview />
      </Suspense>
      <Suspense fallback={<p className="text-sm text-muted-foreground">Chargement du pipeline…</p>}>
        <Pipeline />
      </Suspense>
    </div>
  );
}
