import { Suspense } from "react";
import { Users, FileText, Receipt, TrendingUp, Crown, Trophy } from "lucide-react";
import { getAdminStats, formatMontant } from "@/lib/api";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import { ConfidenceBadge } from "@/components/confidence-badge";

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
    </div>
  );
}
