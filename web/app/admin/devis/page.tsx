import { Suspense } from "react";
import { listDevis } from "@/lib/api";
import DevisTable from "./_components/DevisTable";
import { Skeleton } from "@/components/ui/skeleton";

async function DevisListContent() {
  const { devis } = await listDevis();
  return <DevisTable initialDevis={devis} />;
}

function DevisListSkeleton() {
  return (
    <div className="flex flex-col gap-4">
      <Skeleton className="h-8 w-full max-w-sm" />
      <Skeleton className="h-64 w-full" />
    </div>
  );
}

export default function DevisListPage() {
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">Devis</h1>
      <Suspense fallback={<DevisListSkeleton />}>
        <DevisListContent />
      </Suspense>
    </div>
  );
}
