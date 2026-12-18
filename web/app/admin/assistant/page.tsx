"use client";

import { useEffect, useRef, useState, FormEvent } from "react";
import { Send, Hammer, User, CircleHelp } from "lucide-react";
import { ask, ApiError, type AskFait } from "@/lib/api";
import { ConfidenceBadge } from "@/components/confidence-badge";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

type Entry = {
  id: number;
  question: string;
} & (
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "empty"; reponse: string }
  | { status: "answered"; reponse: string; faits: AskFait[] }
);

const EXAMPLES = [
  "Pourquoi le devis D2026-001 est-il éligible au taux de TVA réduit ?",
  "Quel client a payé le plus ?",
  "Combien de clients avons-nous ?",
];

function FactsList({ faits }: { faits: AskFait[] }) {
  return (
    <div className="mt-3 flex flex-col gap-1.5 border-t pt-3">
      <div className="text-xs font-medium text-muted-foreground">
        {faits.length} fait{faits.length > 1 ? "s" : ""} utilisé{faits.length > 1 ? "s" : ""}
      </div>
      <ol className="flex flex-col gap-1.5">
        {faits.map((fait, i) => (
          <li key={i} className="rounded-lg border bg-background/40 p-2 text-xs">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-mono text-muted-foreground">[{i + 1}]</span>
              <span>
                {fait.sujet} <span className="text-muted-foreground">-[{fait.relation}]-&gt;</span>{" "}
                {fait.element ?? "?"}
              </span>
              <ConfidenceBadge confiance={fait.confiance} />
            </div>
            <div className="mt-1 text-muted-foreground">
              source : {fait.source}
              {fait.note ? ` — ${fait.note}` : ""}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}

function UserBubble({ question }: { question: string }) {
  return (
    <div className="flex items-start justify-end gap-2">
      <div className="max-w-[80%] rounded-2xl rounded-tr-sm bg-primary px-3.5 py-2 text-sm text-primary-foreground">
        {question}
      </div>
      <Avatar size="sm" className="mt-0.5">
        <AvatarFallback>
          <User className="size-3.5" />
        </AvatarFallback>
      </Avatar>
    </div>
  );
}

function AssistantAvatar() {
  return (
    <Avatar size="sm" className="mt-0.5">
      <AvatarFallback className="bg-primary/15 text-primary">
        <Hammer className="size-3.5" />
      </AvatarFallback>
    </Avatar>
  );
}

function AssistantRow({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex items-start gap-2">
      <AssistantAvatar />
      <div className="max-w-[80%]">{children}</div>
    </div>
  );
}

function LoadingBubble() {
  return (
    <AssistantRow>
      <Card className="gap-2 py-3">
        <CardContent className="flex items-center gap-2 px-3.5">
          <Skeleton className="size-2 rounded-full" />
          <Skeleton className="h-3 w-40" />
        </CardContent>
      </Card>
    </AssistantRow>
  );
}

function ErrorBubble({ message }: { message: string }) {
  return (
    <AssistantRow>
      <Card className="gap-1 border-destructive/40 bg-destructive/5 py-3">
        <CardContent className="px-3.5 text-sm text-destructive">{message}</CardContent>
      </Card>
    </AssistantRow>
  );
}

function EmptyBubble({ reponse }: { reponse: string }) {
  return (
    <AssistantRow>
      <Card className="gap-1 border-dashed py-3">
        <CardContent className="flex flex-col gap-1 px-3.5">
          <div className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
            <CircleHelp className="size-3.5" />
            Rien trouvé dans le graphe
          </div>
          <p className="text-sm text-muted-foreground">{reponse}</p>
        </CardContent>
      </Card>
    </AssistantRow>
  );
}

function AnsweredBubble({ reponse, faits }: { reponse: string; faits: AskFait[] }) {
  return (
    <AssistantRow>
      <Card className="py-3">
        <CardContent className="px-3.5">
          <p className="whitespace-pre-wrap text-sm">{reponse}</p>
          <FactsList faits={faits} />
        </CardContent>
      </Card>
    </AssistantRow>
  );
}

export default function AssistantPage() {
  const [entries, setEntries] = useState<Entry[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const viewportRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const viewport = viewportRef.current?.closest("[data-slot=scroll-area-viewport]");
    viewport?.scrollTo({ top: viewport.scrollHeight, behavior: "smooth" });
  }, [entries]);

  async function submitQuestion(question: string) {
    if (!question || busy) return;

    const id = Date.now();
    setEntries((prev) => [...prev, { id, question, status: "loading" }]);
    setInput("");
    setBusy(true);

    try {
      const result = await ask(question);
      setEntries((prev) =>
        prev.map((entry) =>
          entry.id === id
            ? result.faits_utilises.length > 0
              ? { id, question, status: "answered", reponse: result.reponse, faits: result.faits_utilises }
              : { id, question, status: "empty", reponse: result.reponse }
            : entry
        )
      );
    } catch (err) {
      const message =
        err instanceof ApiError
          ? `Erreur ${err.status} : ${err.message}`
          : "Impossible de contacter le serveur. Vérifiez que l'API est démarrée.";
      setEntries((prev) =>
        prev.map((entry) => (entry.id === id ? { id, question, status: "error", message } : entry))
      );
    } finally {
      setBusy(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    submitQuestion(input.trim());
  }

  return (
    <div className="mx-auto flex h-[calc(100vh-7.5rem)] max-w-2xl flex-col gap-4">
      <div>
        <h1 className="text-lg font-semibold">Assistant</h1>
        <p className="text-sm text-muted-foreground">
          Posez une question en français sur un client, un devis ou un produit, ou une question
          globale (&laquo; quel client a payé le plus ? &raquo;). Chaque réponse cite ses sources
          dans le graphe de connaissances.
        </p>
      </div>

      <Card className="flex-1 overflow-hidden py-0">
        <ScrollArea className="h-full">
          <div ref={viewportRef} className="flex flex-col gap-3 p-4">
            {entries.length === 0 && (
              <div className="flex flex-col items-center gap-4 py-10 text-center">
                <p className="text-sm text-muted-foreground">
                  Aucune question posée pour le moment. Essayez par exemple :
                </p>
                <div className="flex flex-wrap justify-center gap-2">
                  {EXAMPLES.map((example) => (
                    <Button
                      key={example}
                      type="button"
                      variant="outline"
                      size="sm"
                      className="h-auto whitespace-normal rounded-full py-1.5 text-left"
                      onClick={() => setInput(example)}
                    >
                      {example}
                    </Button>
                  ))}
                </div>
              </div>
            )}

            {entries.map((entry) => (
              <div key={entry.id} className="flex flex-col gap-2">
                <UserBubble question={entry.question} />
                {entry.status === "loading" && <LoadingBubble />}
                {entry.status === "error" && <ErrorBubble message={entry.message} />}
                {entry.status === "empty" && <EmptyBubble reponse={entry.reponse} />}
                {entry.status === "answered" && (
                  <AnsweredBubble reponse={entry.reponse} faits={entry.faits} />
                )}
              </div>
            ))}
          </div>
        </ScrollArea>
      </Card>

      <form onSubmit={handleSubmit} className="flex gap-2">
        <Input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ex : Pourquoi le devis D2026-001 est-il éligible au taux de TVA réduit ?"
          disabled={busy}
          className="flex-1"
        />
        <Button type="submit" disabled={busy || !input.trim()} size="icon">
          <Send className="size-4" />
        </Button>
      </form>
    </div>
  );
}
