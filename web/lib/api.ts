// Thin typed client for the FastAPI backend (api/main.py). One fetch
// wrapper + one type per response shape the backend actually returns --
// kept here so every page uses the same base URL and error handling
// instead of each page re-implementing its own fetch call.

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
    cache: "no-store",
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(response.status, body.erreur ?? response.statusText);
  }
  return response.json() as Promise<T>;
}

export type DevisSummary = {
  id: string;
  client: string;
  date: string | null;
  montant_cents: number | null;
  taux_tva_pct: number | null;
  statut: string | null;
};

export type DevisListResponse = {
  devis: DevisSummary[];
  total: number;
};

export type DevisDetail = {
  id: string;
  type: string;
  data: Record<string, unknown>;
  source: string;
};

export type DevisLien = {
  relation: string;
  confiance: "certain" | "a_verifier";
  element_lie: { id: string; type: string; label: string } | null;
  source: string;
  note: string;
  // Present only on a second-hop fact (e.g. a product's own
  // SOUMIS_A_LA_REGLE edge, surfaced here because it's one hop further than
  // the devis itself) -- names which first-hop node it was reached through.
  via?: { id: string; type: string; label: string };
};

export type DevisGraphResponse = {
  devis_id: string;
  liens: DevisLien[];
};

export type AskFait = {
  sujet: string;
  relation: string;
  element: string | null;
  confiance: string;
  source: string;
  note: string;
};

export type AskResponse = {
  question: string;
  reponse: string;
  faits_utilises: AskFait[];
};

export function listDevis(): Promise<DevisListResponse> {
  return request<DevisListResponse>("/devis");
}

export function getDevis(id: string): Promise<DevisDetail> {
  return request<DevisDetail>(`/devis/${encodeURIComponent(id)}`);
}

export function getDevisGraph(id: string): Promise<DevisGraphResponse> {
  return request<DevisGraphResponse>(`/devis/${encodeURIComponent(id)}/graph`);
}

export type FactureSummary = {
  id: string;
  label: string;
  piece_ref: string | null;
  date: string | null;
  montant_cents: number | null;
  // Never resolvable to one specific devis (confirmed: invoice amounts
  // never equal any single devis total -- these look like partial/staged
  // payments), only to a client, and only a_verifier.
  client: { id: string; label: string; confiance: string } | null;
  source: string;
};

export type FacturesListResponse = {
  factures: FactureSummary[];
  total: number;
  avertissement?: string;
};

export function listFactures(): Promise<FacturesListResponse> {
  return request<FacturesListResponse>("/factures");
}

export function ask(question: string): Promise<AskResponse> {
  return request<AskResponse>("/ask", {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}

export function formatMontant(cents: number | null): string {
  if (cents === null) return "—";
  return (cents / 100).toLocaleString("fr-FR", { style: "currency", currency: "EUR" });
}
