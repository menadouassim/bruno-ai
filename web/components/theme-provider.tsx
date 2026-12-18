"use client";

import { ThemeProvider as NextThemesProvider } from "next-themes";

// Design language copied from itsneat.digital at the user's request, which
// is light-only -- forced here (not just defaulted) so OS dark-mode
// preference can never flip it, and globals.css no longer defines a .dark
// override to flip to anyway.
export function ThemeProvider({ children }: { children: React.ReactNode }) {
  return (
    <NextThemesProvider attribute="class" forcedTheme="light" enableSystem={false}>
      {children}
    </NextThemesProvider>
  );
}
