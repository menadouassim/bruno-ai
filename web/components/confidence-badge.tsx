import { cn } from "cn";

// Shared across every page that renders a graph fact (devis detail,
// factures, the assistant's cited facts): "certain" and "a_verifier" mean
// something specific in this codebase -- a deterministic derivation vs. a
// text/LLM guess -- and must never look like the same level of confidence
// anywhere. Solid fill + border for "certain", dashed border + no fill for
// "a_verifier": the distinction survives even without color (grayscale,
// colorblind-safe), not just a different hue.
export function ConfidenceBadge({ confiance }: { confiance: string }) {
  const isCertain = confiance === "certain";
  return (
    <span
      title={
        isCertain
          ? "Certain : dérivation déterministe (règle, calcul, clé exacte)"
          : "À vérifier : correspondance textuelle ou estimation, pas un identifiant exact"
      }
      className={cn(
        "inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium leading-none",
        isCertain
          ? "border border-confiance-certain/40 bg-confiance-certain/15 text-confiance-certain"
          : "border border-dashed border-confiance-a-verifier/50 bg-transparent text-confiance-a-verifier"
      )}
    >
      {isCertain ? "Certain" : "À vérifier"}
    </span>
  );
}
