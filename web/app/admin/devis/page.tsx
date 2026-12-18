import { Suspense } from "react";
import { listDevis } from "@/lib/api";
import DevisTable from "./_components/DevisTable";

async function DevisListContent() {
  const { devis } = await listDevis();
  return <DevisTable initialDevis={devis} />;
}

export default function DevisListPage() {
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">Devis</h1>
      <Suspense
        fallback={<p className="text-sm text-neutral-500">Chargement des devis…</p>}
      >
        <DevisListContent />
      </Suspense>
    </div>
  );
}
