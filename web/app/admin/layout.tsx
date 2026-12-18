import Link from "next/link";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-neutral-950 text-neutral-100">
      <header className="border-b border-neutral-800 px-6 py-3 flex items-center gap-6">
        <span className="font-semibold text-sm tracking-wide">Ateliers Michel — Admin</span>
        <nav className="flex gap-4 text-sm">
          <Link href="/admin/devis" className="text-neutral-300 hover:text-white">
            Devis
          </Link>
          <Link href="/admin/factures" className="text-neutral-300 hover:text-white">
            Factures
          </Link>
          <Link href="/admin/assistant" className="text-neutral-300 hover:text-white">
            Assistant
          </Link>
        </nav>
      </header>
      <main className="p-6">{children}</main>
    </div>
  );
}
