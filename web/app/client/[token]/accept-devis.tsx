"use client";

import { useState } from "react";
import { toast } from "sonner";
import { CircleCheck } from "lucide-react";
import { accepterDevisPourClient, ApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";

export function AccepterDevis({
  token,
  initialAccepte,
  initialAccepteLe,
}: {
  token: string;
  initialAccepte: boolean;
  initialAccepteLe: string | null;
}) {
  const [accepte, setAccepte] = useState(initialAccepte);
  const [accepteLe, setAccepteLe] = useState(initialAccepteLe);
  const [busy, setBusy] = useState(false);

  async function handleAccepter() {
    setBusy(true);
    try {
      const resultat = await accepterDevisPourClient(token);
      setAccepte(true);
      setAccepteLe(resultat.accepte_le);
      toast.success("Devis accepté. Merci !");
    } catch (error) {
      const message =
        error instanceof ApiError
          ? "Le lien semble invalide. Contactez Ateliers Michel pour vérifier."
          : "La connexion a échoué. Vérifiez votre connexion internet et réessayez.";
      toast.error(message);
    } finally {
      setBusy(false);
    }
  }

  if (accepte) {
    return (
      <div className="flex items-center gap-2 rounded-lg border border-confiance-certain/40 bg-confiance-certain/10 px-3 py-2 text-sm text-confiance-certain">
        <CircleCheck className="size-4 shrink-0" />
        <span>
          Devis accepté
          {accepteLe ? ` le ${new Date(accepteLe).toLocaleDateString("fr-FR")}` : ""}.
        </span>
      </div>
    );
  }

  return (
    <Button onClick={handleAccepter} disabled={busy} className="w-full sm:w-auto">
      {busy ? "Envoi en cours…" : "Accepter ce devis"}
    </Button>
  );
}
