import type { Metadata } from "next";
import { Inter, Geist_Mono } from "next/font/google";
import { ThemeProvider } from "@/components/theme-provider";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import "./globals.css";

// Design language copied from itsneat.digital (user's request): their site
// ships a licensed "neueHaas" (Neue Haas Grotesk); Inter is the closest
// free match -- same clean, neutral grotesque character.
//
// Bound directly to --font-sans (not --font-inter) -- globals.css's @theme
// block declares `--font-sans: var(--font-sans)`, a circular reference that
// never actually resolved to any real font variable before this: the
// `font-sans` Tailwind utility was silently falling back to the OS default
// font the whole time, regardless of which Google Font was loaded. That's
// likely a real part of what looked wrong.
const inter = Inter({
  variable: "--font-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Ateliers Michel",
  description: "Devis, factures et assistant -- Ateliers Michel",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="fr"
      suppressHydrationWarning
      className={`${inter.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        <ThemeProvider>
          <TooltipProvider>{children}</TooltipProvider>
          <Toaster richColors position="top-right" />
        </ThemeProvider>
      </body>
    </html>
  );
}
