import { Suspense } from "react";
import { listFactures } from "@/lib/api";
import FacturesTable from "./_components/FacturesTable";

async function FacturesListContent() {
  const { factures, avertissement } = await listFactures();
  return (
    <>
      {avertissement && (
        <p className="rounded border border-dashed border-neutral-700 bg-neutral-900 px-3 py-2 text-xs text-neutral-400">
          {avertissement}
        </p>
      )}
      <FacturesTable initialFactures={factures} />
    </>
  );
}

export default function FacturesListPage() {
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">Factures</h1>
      <p className="text-sm text-neutral-400">
        Les factures (argent déjà encaissé) sont distinctes des devis (chiffrages/propositions) --
        voir la note en bas de page.
      </p>
      <Suspense
        fallback={<p className="text-sm text-neutral-500">Chargement des factures…</p>}
      >
        <FacturesListContent />
      </Suspense>
    </div>
  );
}
