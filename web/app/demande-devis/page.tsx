"use client";

// Public, unauthenticated -- the actual first step of the real business
// process ("a client visits the website") that had no presence in this app
// at all before (see api/leads.py's module docstring). Deliberately not
// under web/app/admin/** or web/app/client/**: a prospect here has no
// token, no account, nowhere else to go, same reasoning as the client
// portal's own standalone layout -- just simpler again, since there isn't
// even a specific devis to show.
import { useState } from "react";
import { Hammer, CheckCircle2 } from "lucide-react";
import { demanderDevis, ApiError, type DemandeDevisInput } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";

const EMPTY: DemandeDevisInput = { nom: "", ville: "", description: "", telephone: "", email: "" };

export default function DemandeDevisPage() {
  const [form, setForm] = useState<DemandeDevisInput>(EMPTY);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [generalError, setGeneralError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [sent, setSent] = useState(false);

  function update(field: keyof DemandeDevisInput, value: string) {
    setForm((f) => ({ ...f, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setFieldErrors({});
    setGeneralError(null);
    try {
      await demanderDevis(form);
      setSent(true);
    } catch (err) {
      if (err instanceof ApiError && err.fields) {
        setFieldErrors(err.fields);
      } else {
        setGeneralError(
          "Votre demande n'a pas pu être envoyée. Merci de réessayer dans un instant, ou de nous appeler directement."
        );
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-svh flex-col">
      <header className="flex h-14 shrink-0 items-center justify-center border-b px-4">
        <div className="flex items-center gap-2">
          <div className="flex size-7 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <Hammer className="size-3.5" />
          </div>
          <span className="text-sm font-semibold">Ateliers Michel</span>
        </div>
      </header>
      <main className="flex flex-1 justify-center p-4 sm:p-8">
        <div className="w-full max-w-xl">
          {sent ? (
            <Card>
              <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
                <CheckCircle2 className="size-10 text-confiance-certain" />
                <p className="text-base font-medium">Votre demande a bien été reçue.</p>
                <p className="max-w-sm text-sm text-muted-foreground">
                  Nous vous recontactons très prochainement pour organiser une visite.
                </p>
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>Demander un devis</CardTitle>
                <CardDescription>
                  Décrivez votre projet, nous vous recontactons pour organiser une visite.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleSubmit} className="flex flex-col gap-4">
                  {generalError && (
                    <p className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive">
                      {generalError}
                    </p>
                  )}
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="nom">Nom</Label>
                    <Input
                      id="nom"
                      value={form.nom}
                      onChange={(e) => update("nom", e.target.value)}
                      aria-invalid={!!fieldErrors.nom}
                    />
                    {fieldErrors.nom && <p className="text-xs text-destructive">{fieldErrors.nom}</p>}
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="ville">Ville</Label>
                    <Input
                      id="ville"
                      value={form.ville}
                      onChange={(e) => update("ville", e.target.value)}
                      aria-invalid={!!fieldErrors.ville}
                    />
                    {fieldErrors.ville && <p className="text-xs text-destructive">{fieldErrors.ville}</p>}
                  </div>
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div className="flex flex-col gap-1.5">
                      <Label htmlFor="telephone">Téléphone</Label>
                      <Input
                        id="telephone"
                        value={form.telephone}
                        onChange={(e) => update("telephone", e.target.value)}
                      />
                    </div>
                    <div className="flex flex-col gap-1.5">
                      <Label htmlFor="email">Email</Label>
                      <Input
                        id="email"
                        type="email"
                        value={form.email}
                        onChange={(e) => update("email", e.target.value)}
                      />
                    </div>
                  </div>
                  {fieldErrors.contact && (
                    <p className="text-xs text-destructive">{fieldErrors.contact}</p>
                  )}
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="description">Votre projet</Label>
                    <Textarea
                      id="description"
                      rows={4}
                      value={form.description}
                      onChange={(e) => update("description", e.target.value)}
                      aria-invalid={!!fieldErrors.description}
                      placeholder="Ex. : remplacement des fenêtres du salon, pose d'un volet roulant…"
                    />
                    {fieldErrors.description && (
                      <p className="text-xs text-destructive">{fieldErrors.description}</p>
                    )}
                  </div>
                  <Button type="submit" disabled={submitting} className="mt-2">
                    {submitting ? "Envoi…" : "Envoyer ma demande"}
                  </Button>
                </form>
              </CardContent>
            </Card>
          )}
        </div>
      </main>
    </div>
  );
}
