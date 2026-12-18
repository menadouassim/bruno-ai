import { Hammer } from "lucide-react";

// Deliberately not the admin shell (web/app/admin/layout.tsx): a client
// opening their own devis link has exactly one page to see and nowhere
// else to go, so there is no sidebar and no navigation to anything else --
// just the brand mark and the page itself.
export default function ClientLayout({ children }: { children: React.ReactNode }) {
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
        <div className="w-full max-w-2xl">{children}</div>
      </main>
    </div>
  );
}
