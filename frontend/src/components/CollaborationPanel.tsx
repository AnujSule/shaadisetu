import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  createEventInvitation,
  listAuditLogs,
  listEventInvitations,
  listEventMembers,
  removeEventMember,
  revokeEventInvitation,
  transferEventOwnership,
  updateEventMemberRole,
} from "../api/client";
import type {
  AuditLogEntry,
  EventInvitation,
  EventMember,
  EventRole,
  User,
} from "../types/domain";

interface CollaborationPanelProps {
  eventId: string;
  currentUser: User | null;
  myRole: EventRole;
  refreshToken: number;
  onMembershipChanged: () => Promise<void>;
}

const ROLE_BADGE_STYLES: Record<EventRole, string> = {
  owner: "border-[#E5D3B3] bg-[#FBF6EC] text-[#8C6223]",
  admin: "border-purple-200 bg-purple-50 text-purple-800",
  planner: "border-sky-200 bg-sky-50 text-sky-800",
  viewer: "border-stone-200 bg-stone-100 text-stone-700",
};

export function CollaborationPanel({
  eventId,
  currentUser,
  myRole,
  refreshToken,
  onMembershipChanged,
}: CollaborationPanelProps) {
  const [members, setMembers] = useState<EventMember[]>([]);
  const [invitations, setInvitations] = useState<EventInvitation[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [auditCursor, setAuditCursor] = useState<string | null>(null);
  const [entityFilter, setEntityFilter] = useState<string>("");

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<EventRole>("planner");
  const [issuedToken, setIssuedToken] = useState<{
    email: string;
    token: string;
  } | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  const canManageTeam = myRole === "owner" || myRole === "admin";
  const isOwner = myRole === "owner";

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [memberRes, auditRes, invRes] = await Promise.all([
        listEventMembers(eventId),
        listAuditLogs(eventId, {
          limit: 25,
          entityType: entityFilter || undefined,
        }),
        canManageTeam ? listEventInvitations(eventId) : Promise.resolve({ items: [] }),
      ]);
      setMembers(memberRes.items);
      setAuditLogs(auditRes.items);
      setAuditCursor(auditRes.next_cursor);
      setInvitations(invRes.items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load team and audit history"
      );
    } finally {
      setLoading(false);
    }
  }, [canManageTeam, entityFilter, eventId]);

  useEffect(() => {
    void loadData();
  }, [loadData, refreshToken]);

  const handleInvite = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setStatus(null);
    setIssuedToken(null);
    try {
      const res = await createEventInvitation(eventId, inviteEmail.trim(), inviteRole);
      setIssuedToken({ email: res.invitation.email, token: res.invite_token });
      setInviteEmail("");
      setStatus(`Invitation created for ${res.invitation.email} (${res.invitation.role}).`);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create invitation");
    }
  };

  const handleRevoke = async (inv: EventInvitation) => {
    setError(null);
    try {
      await revokeEventInvitation(eventId, inv.invitation_id);
      setStatus(`Revoked invitation for ${inv.email}.`);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke invitation");
    }
  };

  const handleRoleChange = async (member: EventMember, role: EventRole) => {
    setError(null);
    try {
      await updateEventMemberRole(eventId, member.user_id, role);
      setStatus(`Updated ${member.display_name ?? member.email} to ${role}.`);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update role");
    }
  };

  const handleRemoveMember = async (member: EventMember) => {
    const label = member.display_name ?? member.email ?? member.user_id;
    const isSelf = currentUser?.user_id === member.user_id;
    if (
      !window.confirm(
        isSelf
          ? "Leave this wedding event?"
          : `Remove ${label} from this wedding event?`
      )
    ) {
      return;
    }
    setError(null);
    try {
      await removeEventMember(eventId, member.user_id);
      if (isSelf) {
        await onMembershipChanged();
      } else {
        setStatus(`Removed ${label}.`);
        await loadData();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove member");
    }
  };

  const handleTransferOwnership = async (member: EventMember) => {
    const label = member.display_name ?? member.email ?? member.user_id;
    if (
      !window.confirm(
        `Transfer ownership to ${label}? You will become an administrator.`
      )
    ) {
      return;
    }
    setError(null);
    try {
      await transferEventOwnership(eventId, member.user_id);
      setStatus(`Ownership transferred to ${label}.`);
      await onMembershipChanged();
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to transfer ownership");
    }
  };

  const handleLoadMoreAudit = async () => {
    if (!auditCursor) return;
    try {
      const more = await listAuditLogs(eventId, {
        limit: 25,
        cursor: auditCursor,
        entityType: entityFilter || undefined,
      });
      setAuditLogs((prev) => [...prev, ...more.items]);
      setAuditCursor(more.next_cursor);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load older audit entries");
    }
  };

  return (
    <div className="space-y-6">
      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          {error}
        </div>
      )}
      {status && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {status}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-[#E7DDD0] bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-semibold text-[#2B1D1B]">
              Collaborators ({members.length})
            </h3>
            <span
              className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold uppercase ${ROLE_BADGE_STYLES[myRole]}`}
            >
              Your role: {myRole}
            </span>
          </div>

          {loading ? (
            <p className="mt-4 text-sm text-[#6B544F]">Loading collaborators...</p>
          ) : (
            <ul className="mt-4 divide-y divide-[#F1E8DC]">
              {members.map((member) => {
                const isSelf = currentUser?.user_id === member.user_id;
                const canEditTarget =
                  member.role !== "owner" &&
                  (isOwner || (myRole === "admin" && member.role !== "admin"));
                return (
                  <li
                    key={member.user_id}
                    className="flex flex-wrap items-center justify-between gap-3 py-3"
                  >
                    <div>
                      <p className="text-sm font-semibold text-[#2B1D1B]">
                        {member.display_name ?? "Organizer"}
                        {isSelf && (
                          <span className="ml-2 text-xs font-normal text-[#7A635E]">
                            (You)
                          </span>
                        )}
                      </p>
                      <p className="text-xs text-[#6B544F]">{member.email}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      {canEditTarget ? (
                        <select
                          aria-label={`Role for ${member.display_name ?? member.email}`}
                          value={member.role}
                          onChange={(e) =>
                            void handleRoleChange(member, e.target.value as EventRole)
                          }
                          className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-2 py-1 text-xs font-medium text-[#2B1D1B]"
                        >
                          {isOwner && <option value="admin">Admin</option>}
                          <option value="planner">Planner</option>
                          <option value="viewer">Viewer</option>
                        </select>
                      ) : (
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold uppercase ${ROLE_BADGE_STYLES[member.role]}`}
                        >
                          {member.role}
                        </span>
                      )}

                      {isOwner && !isSelf && (
                        <button
                          type="button"
                          onClick={() => void handleTransferOwnership(member)}
                          className="rounded-lg border border-[#E5D3B3] bg-[#FBF6EC] px-2.5 py-1 text-xs font-medium text-[#8C6223] hover:bg-[#F5E9CE]"
                        >
                          Make Owner
                        </button>
                      )}

                      {(canEditTarget || (isSelf && member.role !== "owner")) && (
                        <button
                          type="button"
                          onClick={() => void handleRemoveMember(member)}
                          className="rounded-lg border border-rose-200 px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                        >
                          {isSelf ? "Leave" : "Remove"}
                        </button>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        {canManageTeam ? (
          <section className="rounded-2xl border border-[#E7DDD0] bg-white p-6 shadow-sm">
            <h3 className="text-lg font-semibold text-[#2B1D1B]">
              Invite Organizer
            </h3>
            <p className="mt-1 text-xs text-[#6B544F]">
              Invitations generate a one-time token tied strictly to the recipient&apos;s email address.
            </p>
            <form
              className="mt-4 flex flex-wrap gap-2"
              onSubmit={(e) => void handleInvite(e)}
            >
              <input
                type="email"
                required
                aria-label="Collaborator email"
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                placeholder="planner@example.com"
                className="min-w-[200px] flex-1 rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              />
              <select
                aria-label="Invitation role"
                value={inviteRole}
                onChange={(e) => setInviteRole(e.target.value as EventRole)}
                className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-3 py-2 text-sm text-[#2B1D1B]"
              >
                {isOwner && <option value="admin">Admin</option>}
                <option value="planner">Planner</option>
                <option value="viewer">Viewer</option>
              </select>
              <button
                type="submit"
                className="rounded-lg bg-[#6D1D3A] px-4 py-2 text-sm font-medium text-white hover:bg-[#56142C]"
              >
                Invite
              </button>
            </form>

            {issuedToken && (
              <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                <p className="font-semibold">
                  One-time invite token for {issuedToken.email} (shown once):
                </p>
                <code className="mt-1 block break-all rounded bg-white px-2 py-1 font-mono text-[11px] text-[#2B1D1B]">
                  {issuedToken.token}
                </code>
              </div>
            )}

            <h4 className="mt-6 text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
              Invitations ({invitations.length})
            </h4>
            {invitations.length === 0 ? (
              <p className="mt-2 text-xs text-[#7A635E]">No invitations sent yet.</p>
            ) : (
              <ul className="mt-2 divide-y divide-[#F1E8DC]">
                {invitations.map((inv) => (
                  <li
                    key={inv.invitation_id}
                    className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-xs"
                  >
                    <div>
                      <span className="font-medium text-[#2B1D1B]">{inv.email}</span>{" "}
                      <span className="text-[#6B544F]">({inv.role})</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-[#FAF7F2] px-2 py-0.5 font-medium uppercase text-[#6B544F]">
                        {inv.status}
                      </span>
                      {inv.status === "pending" &&
                        (isOwner || inv.role !== "admin") && (
                          <button
                            type="button"
                            onClick={() => void handleRevoke(inv)}
                            className="text-rose-700 hover:underline"
                          >
                            Revoke
                          </button>
                        )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        ) : (
          <section className="rounded-2xl border border-[#E7DDD0] bg-white p-6 shadow-sm">
            <h3 className="text-lg font-semibold text-[#2B1D1B]">Permissions</h3>
            <p className="mt-2 text-sm text-[#6B544F]">
              You have <strong className="capitalize">{myRole}</strong> access on this wedding.
              Only event administrators and the owner can invite or manage collaborators.
            </p>
          </section>
        )}
      </div>

      <section className="rounded-2xl border border-[#E7DDD0] bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold text-[#2B1D1B]">Audit History</h3>
            <p className="text-xs text-[#6B544F]">
              Immutable record of who edited guests, floor plans, seating assignments, and roles.
            </p>
          </div>
          <select
            aria-label="Filter audit logs by entity"
            value={entityFilter}
            onChange={(e) => setEntityFilter(e.target.value)}
            className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-3 py-1.5 text-xs font-medium text-[#2B1D1B]"
          >
            <option value="">All entities</option>
            <option value="event">Event</option>
            <option value="layout">Layout</option>
            <option value="layout_snapshot">Layout Snapshot</option>
            <option value="table">Table</option>
            <option value="guest">Guest</option>
            <option value="conflict">Conflict</option>
            <option value="plan">Seating Plan</option>
            <option value="seat_assignment">Seat Assignment</option>
            <option value="member">Team / Members</option>
          </select>
        </div>

        {auditLogs.length === 0 ? (
          <p className="mt-4 text-sm text-[#7A635E]">No audit entries found.</p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full divide-y divide-[#F1E8DC] text-left text-xs">
              <thead>
                <tr className="text-[#6B544F]">
                  <th className="py-2 pr-4 font-semibold">When</th>
                  <th className="py-2 pr-4 font-semibold">Actor</th>
                  <th className="py-2 pr-4 font-semibold">Action</th>
                  <th className="py-2 font-semibold">Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F7F1E7]">
                {auditLogs.map((entry) => (
                  <tr key={entry.audit_id}>
                    <td className="whitespace-nowrap py-2.5 pr-4 text-[#7A635E]">
                      {new Date(entry.created_at).toLocaleString()}
                    </td>
                    <td className="py-2.5 pr-4 font-medium text-[#2B1D1B]">
                      {entry.actor}
                    </td>
                    <td className="whitespace-nowrap py-2.5 pr-4">
                      <code className="rounded bg-[#FAF7F2] px-1.5 py-0.5 text-[11px] text-[#6D1D3A]">
                        {entry.action}
                      </code>
                    </td>
                    <td className="py-2.5 text-[#3D2B27]">{entry.summary}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {auditCursor && (
          <button
            type="button"
            onClick={() => void handleLoadMoreAudit()}
            className="mt-4 rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-3.5 py-1.5 text-xs font-medium text-[#3D2B27] hover:bg-[#F1E8DC]"
          >
            Load older activity
          </button>
        )}
      </section>
    </div>
  );
}
