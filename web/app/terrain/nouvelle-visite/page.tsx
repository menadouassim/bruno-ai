"use client";

// Public (no login exists anywhere in this app) -- the field/worker-visit
// intake: a technician on-site fills this instead of a paper/phone note.
// Scoped to exactly the fields api/graph.py's rule-detection already reads
// (see api/field_visits.py's module docstring) -- everything else goes in
// the free-text notes field, same as how a hand-written note works today.
import { useState } from "react";
import { Hammer, CheckCircle2 } from "lucide-react";
import { creerVisiteTerrain, ApiError, type VisiteTerrainInput } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { cn } from "cn";

// Tri-state, not a checkbox: "inconnu" (not asked / not observed) is
// genuinely different from "non" -- the graph's rule-detection only fires
// on an explicit false/true, never on an absent field, so collapsing
// "inconnu" into "non" here would fabricate a certain-looking signal the
// visit never actually gave.
function TriStateToggle({
  value,
  onChange,
  labels = ["Oui", "Non", "Inconnu"],
}: {
  value: boolean | null;
  onChange: (v: boolean | null) => void;
  labels?: [string, string, string];
}) {
  const options: [boolean | null, string][] = [
    [true, labels[0]],
    [false, labels[1]],
    [null, labels[2]],
  ];
  return (
    <div className="inline-flex overflow-hidden rounded-full border">
      {options.map(([optionValue, label]) => (
        <button
          key={label}
          type="button"
          onClick={() => onChange(optionValue)}
          className={cn(
            "px-3 py-1.5 text-sm transition-colors",
            value === optionValue
              ? "bg-primary text-primary-foreground"
              : "bg-transparent text-muted-foreground hover:text-foreground"
          )}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

const EMPTY: VisiteTerrainInput = {
  dossier: "",
  notes_libres: "",
  etage: null,
  ascenseur: null,
  local_commercial_au_rez_de_chaussee: null,
  materiau_existant_a_deposer: "",
};

export default function NouvelleVisitePage() {
  const [form, setForm] = useState<VisiteTerrainInput>(EMPTY);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [generalError, setGeneralError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [sent, setSent] = useState(false);

  function update<K extends keyof VisiteTerrainInput>(field: K, value: VisiteTerrainInput[K]) {
    setForm((f) => ({ ...f, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setFieldErrors({});
    setGeneralError(null);
    try {
      await creerVisiteTerrain(form);
      setSent(true);
    } catch (err) {
      if (err instanceof ApiError && err.fields) {
        setFieldErrors(err.fields);
      } else {
        setGeneralError("La visite n'a pas pu être enregistrée. Merci de réessayer.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  function nouvelleVisite() {
    setForm(EMPTY);
    setSent(false);
  }

  return (
    <div className="flex min-h-svh flex-col">
      <header className="flex h-14 shrink-0 items-center justify-center border-b px-4">
        <div className="flex items-center gap-2">
          <div className="flex size-7 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <Hammer className="size-3.5" />
          </div>
          <span className="text-sm font-semibold">Ateliers Michel -- Visite terrain</span>
        </div>
      </header>
      <main className="flex flex-1 justify-center p-4 sm:p-8">
        <div className="w-full max-w-xl">
          {sent ? (
            <Card>
              <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
                <CheckCircle2 className="size-10 text-confiance-certain" />
                <p className="text-base font-medium">Visite enregistrée.</p>
                <Button onClick={nouvelleVisite} variant="outline">Nouvelle visite</Button>
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>Nouvelle visite</CardTitle>
                <CardDescription>
                  Pour un dossier existant ou un nouveau client -- un seul écran, tout est optionnel
                  sauf le dossier et les notes.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleSubmit} className="flex flex-col gap-5">
                  {generalError && (
                    <p className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive">
                      {generalError}
                    </p>
                  )}
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="dossier">Dossier / nom du client</Label>
                    <Input
                      id="dossier"
                      value={form.dossier}
                      onChange={(e) => update("dossier", e.target.value)}
                      aria-invalid={!!fieldErrors.dossier}
                    />
                    {fieldErrors.dossier && (
                      <p className="text-xs text-destructive">{fieldErrors.dossier}</p>
                    )}
                  </div>

                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="etage">Étage</Label>
                    <Input
                      id="etage"
                      type="number"
                      inputMode="numeric"
                      value={form.etage ?? ""}
                      onChange={(e) => update("etage", e.target.value === "" ? null : Number(e.target.value))}
                      className="max-w-[8rem]"
                    />
                  </div>

                  <div className="flex flex-col gap-2">
                    <Label>Ascenseur</Label>
                    <TriStateToggle value={form.ascenseur ?? null} onChange={(v) => update("ascenseur", v)} />
                  </div>

                  <div className="flex flex-col gap-2">
                    <Label>Local commercial au rez-de-chaussée</Label>
                    <TriStateToggle
                      value={form.local_commercial_au_rez_de_chaussee ?? null}
                      onChange={(v) => update("local_commercial_au_rez_de_chaussee", v)}
                    />
                  </div>

                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="materiau">Matériau existant à déposer (si applicable)</Label>
                    <Input
                      id="materiau"
                      placeholder="Ex. : bois, alu…"
                      value={form.materiau_existant_a_deposer}
                      onChange={(e) => update("materiau_existant_a_deposer", e.target.value)}
                    />
                  </div>

                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="notes">Notes</Label>
                    <Textarea
                      id="notes"
                      rows={5}
                      value={form.notes_libres}
                      onChange={(e) => update("notes_libres", e.target.value)}
                      aria-invalid={!!fieldErrors.notes_libres}
                      placeholder="Ce qui a été constaté sur place, mesures, remarques…"
                    />
                    {fieldErrors.notes_libres && (
                      <p className="text-xs text-destructive">{fieldErrors.notes_libres}</p>
                    )}
                  </div>

                  <Button type="submit" disabled={submitting}>
                    {submitting ? "Enregistrement…" : "Enregistrer la visite"}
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
