// Thin typed client for the FastAPI backend (api/main.py). One fetch
// wrapper + one type per response shape the backend actually returns --
// kept here so every page uses the same base URL and error handling
// instead of each page re-implementing its own fetch call.

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

export class ApiError extends Error {
  status: number;
  // POST /leads's validation errors come back as {"erreur": {field: msg}},
  // not a plain string like every other error in this API -- carried here
  // so a caller that needs per-field messages (the lead form) can read
  // them, while `.message` stays a sensible string for callers that don't.
  fields?: Record<string, string>;
  constructor(status: number, erreur: unknown, statusText: string) {
    const isFieldErrors = erreur && typeof erreur === "object" && !Array.isArray(erreur);
    const message = isFieldErrors
      ? Object.values(erreur as Record<string, string>).join(" ")
      : (erreur as string | undefined) ?? statusText;
    super(message);
    this.status = status;
    if (isFieldErrors) this.fields = erreur as Record<string, string>;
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
    throw new ApiError(response.status, body.erreur, response.statusText);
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
  // Admin-only: the client's own share-link token, to copy/send. Never
  // shown anywhere a client-facing page would expose it to someone else.
  client_link_token: string;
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
  client_link_token: string;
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

export type AdminStats = {
  nombre_clients: number;
  nombre_devis: number;
  devis_signes: number;
  devis_statut_inconnu: number;
  montant_total_facture_cents: number;
  nombre_factures: number;
  devis_plus_cher: { id: string; label: string; montant_cents: number } | null;
  facture_plus_grosse: { piece_ref: string | null; label: string; montant_cents: number } | null;
  client_paie_plus: { label: string; montant_cents: number; confiance: string } | null;
  client_plus_devis: { label: string; nombre_devis: number } | null;
  avertissement_securite: string | null;
};

export function getAdminStats(): Promise<AdminStats> {
  return request<AdminStats>("/admin/stats");
}

export type ClientDevisView = {
  devis_id: string;
  data: Record<string, unknown>;
  liens: DevisLien[];
  factures: { label: string; montant_cents: number | null; date: string | null }[];
  deja_accepte: boolean;
  accepte_le: string | null;
};

export function getDevisForClient(token: string): Promise<ClientDevisView> {
  return request<ClientDevisView>(`/client/devis/${encodeURIComponent(token)}`);
}

export function accepterDevisPourClient(token: string): Promise<{ devis_id: string; accepte_le: string }> {
  return request(`/client/devis/${encodeURIComponent(token)}/accepter`, { method: "POST" });
}

export type PipelineCard = {
  id: string;
  client: string;
  montant_cents: number | null;
  date: string | null;
  // Client-level signals, not devis-level -- see api/pipeline.py: a true
  // value means "this client has one of these somewhere", never "this
  // exact devis has one".
  a_une_note_visite: boolean;
  a_un_chantier: boolean;
  a_une_facture: boolean;
};

export type PipelineColumn = {
  statut: string | null;
  titre: string;
  devis: PipelineCard[];
};

export type PipelineResponse = {
  colonnes: PipelineColumn[];
};

export function getAdminPipeline(): Promise<PipelineResponse> {
  return request<PipelineResponse>("/admin/pipeline");
}

export type DemandeDevisInput = {
  nom: string;
  ville: string;
  description: string;
  telephone?: string;
  email?: string;
};

export type Lead = {
  id: string;
  nom: string;
  ville: string;
  description: string;
  telephone: string | null;
  email: string | null;
  recu_le: string;
  statut: "nouveau" | "traite";
};

export function demanderDevis(input: DemandeDevisInput): Promise<Lead> {
  return request<Lead>("/leads", { method: "POST", body: JSON.stringify(input) });
}

export type VisiteTerrainInput = {
  dossier: string;
  notes_libres: string;
  etage?: number | null;
  ascenseur?: boolean | null;
  local_commercial_au_rez_de_chaussee?: boolean | null;
  materiau_existant_a_deposer?: string;
};

export type VisiteTerrainRecord = {
  dossier: string;
  texte_source: string;
  source: string;
  recu_le: string;
  etage?: number;
  ascenseur?: boolean;
  local_commercial_au_rez_de_chaussee?: boolean;
  menuiseries?: { materiau_existant: string; depose_note_source: string }[];
};

export function creerVisiteTerrain(input: VisiteTerrainInput): Promise<VisiteTerrainRecord> {
  return request<VisiteTerrainRecord>("/field-visits", { method: "POST", body: JSON.stringify(input) });
}
