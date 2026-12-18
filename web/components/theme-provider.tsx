"use client";

import { ThemeProvider as NextThemesProvider } from "next-themes";

// This whole app was designed dark-first; force dark as the default rather
// than following the OS/"system" preference, which would otherwise flash
// or stay light for anyone whose system is in light mode.
export function ThemeProvider({ children }: { children: React.ReactNode }) {
  return (
    <NextThemesProvider attribute="class" defaultTheme="dark" enableSystem={false}>
      {children}
    </NextThemesProvider>
  );
}
