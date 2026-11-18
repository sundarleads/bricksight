import { sentence } from "@/lib/needs";
import { Badge } from "@/components/ui/badge";
import { Card, Placeholder } from "@/components/ui/card";
import { daysUntil, entitlementList, plural } from "@/lib/format";
import type { MeData } from "@/lib/types";

/** Chips for workspace admin, catalog rights and metastore admin. */
function Roles({ me }: { me: MeData }) {
  const roles = me.roles;
  return (
    <div className="flex flex-wrap gap-1">
      {roles.workspace_admin && <Badge tone="ok" className="px-2 text-[11px]">Workspace admin</Badge>}
      {roles.can_create_catalogs && <Badge tone="ok" className="px-2 text-[11px]">Can create catalogs</Badge>}
      {roles.metastore_admin !== null && <Badge tone={roles.metastore_admin ? "ok" : "grey"} className="px-2 text-[11px]">{roles.metastore_admin ? "Metastore admin" : "Not metastore admin"}</Badge>}
    </div>
  );
}

function Field({ label, children, tone }: { label: string; children: React.ReactNode; tone?: "bad" }) {
  return (
    <div>
      <div className="text-xs text-muted">{label}</div>
      <div className={`mt-0.5 text-sm font-medium ${tone === "bad" ? "text-[#a1281f]" : ""}`}>{children}</div>
    </div>
  );
}

function tokenLine(me: MeData): { text: string; tone?: "bad" } {
  if (me.tokens.length === 0) return { text: "No tokens" };
  const soon = me.tokens
    .map((t) => (t.expiry_time ? daysUntil(t.expiry_time) : null))
    .filter((d): d is number => d !== null && d <= 30)
    .sort((a, b) => a - b);
  if (soon.length === 0) return { text: `${plural(me.tokens.length, "token")}, none expire in 30 days` };
  const first = soon[0];
  const when = first < 0 ? "expired" : `expires in ${plural(first, "day")}`;
  return { text: soon.length === 1 ? `1 ${when}` : `${soon.length} expire soon, first ${when}`, tone: "bad" };
}

/** The logged-in admin. Name and email are in the avatar menu, so they do not repeat here. */
export function MePanel({ me, error, workspace }: { me?: MeData; error?: string; workspace: string | null }) {
  const token = me ? tokenLine(me) : null;
  return (
    <Card aria-label="Your details">
      <h1 className="text-xl font-semibold tracking-tight">{me ? `Welcome, ${me.first_name}` : "Welcome"}</h1>
      <p className="mt-0.5 text-xs text-muted">Here is the state of {workspace ?? "this workspace"} today.</p>
      <div className="my-4 h-px bg-line-soft" />
      {error && <p className="text-sm text-muted">Your details are not available: {sentence(error)}</p>}
      {!error && (
        <>
          <div className="flex flex-col gap-3">
            <Field label="My roles">{me ? <Roles me={me} /> : <Placeholder className="w-44" />}</Field>
            <Field label="My groups">{me ? me.groups.join(", ") || "No groups" : <Placeholder className="w-32" />}</Field>
            <Field label="Entitlements">
              {me ? entitlementList(me.entitlements) || "Through groups only" : <Placeholder className="w-44" />}
            </Field>
            <Field label="Catalogs I own">
              {me ? (
                me.catalogs_owned ?? <span title={me.notes.join(". ")}>Not known</span>
              ) : (
                <Placeholder className="w-8" />
              )}
            </Field>
            <Field label="My tokens" tone={token?.tone}>
              {token ? token.text : <Placeholder className="w-36" />}
            </Field>
          </div>
        </>
      )}
    </Card>
  );
}
