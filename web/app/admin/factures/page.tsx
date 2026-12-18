import { Suspense } from "react";
import { Receipt, TrendingUp } from "lucide-react";
import { listFactures, formatMontant } from "@/lib/api";
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import FacturesTable from "./_components/FacturesTable";

function StatCard({
  icon: Icon,
  label,
  value,
}: {
  icon: React.ElementType;
  label: string;
  value: string;
}) {
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardDescription>{label}</CardDescription>
        <Icon className="size-4 text-muted-foreground" />
      </CardHeader>
      <CardContent>
        <div className="text-2xl font-semibold tracking-tight">{value}</div>
      </CardContent>
    </Card>
  );
}

async function FacturesListContent() {
  const { factures, total, avertissement } = await listFactures();
  const montantTotalCents = factures.reduce(
    (sum, f) => sum + (f.montant_cents ?? 0),
    0
  );

  return (
    <div className="flex flex-col gap-4">
      {avertissement && (
        <Card className="border-dashed">
          <CardContent className="py-3 text-sm text-muted-foreground">
            {avertissement}
          </CardContent>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <StatCard icon={Receipt} label="Factures" value={String(total)} />
        <StatCard
          icon={TrendingUp}
          label="Montant total"
          value={formatMontant(montantTotalCents)}
        />
      </div>

      <FacturesTable initialFactures={factures} />
    </div>
  );
}

function FacturesListSkeleton() {
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-24 w-full" />
      </div>
      <Skeleton className="h-9 w-full max-w-sm" />
      <Skeleton className="h-64 w-full" />
    </div>
  );
}

export default function FacturesListPage() {
  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-lg font-semibold">Factures</h1>
        <p className="text-sm text-muted-foreground">
          Les factures (argent déjà encaissé) sont distinctes des devis (chiffrages/propositions)
          -- voir la note en bas de page.
        </p>
      </div>
      <Suspense fallback={<FacturesListSkeleton />}>
        <FacturesListContent />
      </Suspense>
    </div>
  );
}
