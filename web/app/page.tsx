import Link from "next/link";
import {
  Hammer, AppWindow, DoorOpen, Columns3, Blinds, Ruler,
  ClipboardList, Hourglass, FileCheck2, ArrowRight,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";

// The real catalog categories (data/raw/2-Referentiels-Ateliers-Michel.xlsx),
// not invented -- "Agencement sur mesure" is genuinely one of the 7.
const SERVICES = [
  { icon: AppWindow, title: "Fenêtres", description: "Aluminium, PVC ou bois, sur mesure." },
  { icon: DoorOpen, title: "Portes d'entrée", description: "Sécurité et isolation, tous styles." },
  { icon: Columns3, title: "Baies vitrées", description: "Coulissantes ou à galandage." },
  { icon: Blinds, title: "Volets roulants", description: "Manuels ou motorisés." },
  { icon: Ruler, title: "Agencement sur mesure", description: "Menuiserie intérieure et extérieure." },
];

// The real 3-step flow this project actually built (client request ->
// on-site visit -> devis with its own "why") -- not a generic marketing
// funnel, the literal process behind /demande-devis, /terrain/nouvelle-
// visite, and /admin/devis/[id]'s rule explanations.
const ETAPES = [
  { icon: ClipboardList, title: "Vous nous contactez", description: "Décrivez votre projet en ligne, nous vous recontactons rapidement." },
  { icon: Hourglass, title: "Nous visitons votre chantier", description: "Un technicien se déplace pour prendre les mesures et les contraintes réelles." },
  { icon: FileCheck2, title: "Vous recevez votre devis", description: "Détaillé, avec le taux de TVA applicable et pourquoi." },
];

export default function LandingPage() {
  return (
    <div className="flex min-h-svh flex-col">
      <header className="flex h-16 shrink-0 items-center justify-between border-b px-4 sm:px-8">
        <div className="flex items-center gap-2">
          <div className="flex size-8 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <Hammer className="size-4" />
          </div>
          <span className="font-semibold">Ateliers Michel</span>
        </div>
        <div className="flex items-center gap-4">
          <Link href="/admin" className="text-xs text-muted-foreground hover:text-foreground">
            Espace professionnel
          </Link>
          <Button size="sm" render={<Link href="/demande-devis">Demander un devis</Link>} />
        </div>
      </header>

      <main className="flex-1">
        <section className="flex flex-col items-start gap-6 px-4 py-20 sm:px-8 sm:py-28">
          <h1 className="max-w-2xl text-4xl font-medium tracking-tight sm:text-6xl">
            Menuiserie sur mesure, de la visite au devis clair.
          </h1>
          <p className="max-w-lg text-lg text-muted-foreground">
            Fenêtres, portes, baies vitrées et volets roulants -- un devis qui explique
            lui-même pourquoi, pas seulement combien.
          </p>
          <Button
            size="lg"
            className="mt-2"
            render={
              <Link href="/demande-devis">
                Demander un devis <ArrowRight className="size-4" />
              </Link>
            }
          />
        </section>

        <section className="border-t px-4 py-16 sm:px-8">
          <h2 className="mb-8 text-sm font-medium uppercase tracking-wide text-muted-foreground">
            Nos services
          </h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {SERVICES.map((service) => (
              <Card key={service.title}>
                <CardHeader>
                  <service.icon className="size-5 text-primary" />
                  <CardTitle className="text-base">{service.title}</CardTitle>
                  <CardDescription>{service.description}</CardDescription>
                </CardHeader>
              </Card>
            ))}
          </div>
        </section>

        <section className="border-t px-4 py-16 sm:px-8">
          <h2 className="mb-8 text-sm font-medium uppercase tracking-wide text-muted-foreground">
            Comment ça marche
          </h2>
          <div className="grid grid-cols-1 gap-8 sm:grid-cols-3">
            {ETAPES.map((etape, i) => (
              <div key={etape.title} className="flex flex-col gap-2">
                <div className="flex items-center gap-2 text-muted-foreground">
                  <etape.icon className="size-5" />
                  <span className="text-sm">Étape {i + 1}</span>
                </div>
                <h3 className="text-lg font-medium">{etape.title}</h3>
                <p className="text-sm text-muted-foreground">{etape.description}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="border-t px-4 py-16 text-center sm:px-8">
          <h2 className="text-2xl font-medium">Prêt à démarrer votre projet ?</h2>
          <Button
            size="lg"
            className="mt-6"
            render={
              <Link href="/demande-devis">
                Demander un devis <ArrowRight className="size-4" />
              </Link>
            }
          />
        </section>
      </main>

      <footer className="border-t px-4 py-6 text-center text-xs text-muted-foreground sm:px-8">
        Ateliers Michel -- Menuiserie
      </footer>
    </div>
  );
}
