import type { EventSummaryStats } from "../types/domain";

interface OverviewCardsProps {
  summary: EventSummaryStats;
}

export function OverviewCards({ summary }: OverviewCardsProps) {
  const activeGuests = summary.confirmed_guests + summary.late_rsvp_guests;
  const seatHeadroom = summary.total_capacity - activeGuests;

  return (
    <section
      aria-label="Wedding summary statistics"
      className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4"
    >
      <div className="rounded-xl border border-[#E7DDD0] bg-white p-5 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wider text-[#7A635E]">
          Guest Directory
        </p>
        <p className="mt-2 text-3xl font-semibold tracking-tight text-[#2B1D1B]">
          {summary.total_guests}
        </p>
        <p className="mt-2 text-xs text-[#6B544F]">
          <span className="font-medium text-emerald-700">
            {summary.confirmed_guests} confirmed
          </span>
          {" · "}
          <span className="font-medium text-amber-700">
            {summary.late_rsvp_guests} late RSVP
          </span>
          {" · "}
          <span>{summary.declined_guests} declined</span>
        </p>
      </div>

      <div className="rounded-xl border border-[#E7DDD0] bg-white p-5 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wider text-[#7A635E]">
          Venue Tables
        </p>
        <p className="mt-2 text-3xl font-semibold tracking-tight text-[#2B1D1B]">
          {summary.total_tables}
        </p>
        <p className="mt-2 text-xs text-[#6B544F]">
          <span className="font-medium text-[#2B1D1B]">
            {summary.total_capacity} total seats
          </span>
          {" · "}
          <span
            className={
              seatHeadroom >= 0 ? "text-emerald-700" : "font-medium text-rose-700"
            }
          >
            {seatHeadroom >= 0
              ? `${seatHeadroom} spare seats`
              : `${Math.abs(seatHeadroom)} seat deficit`}
          </span>
        </p>
      </div>

      <div className="rounded-xl border border-[#E7DDD0] bg-white p-5 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wider text-[#7A635E]">
          Accessibility &amp; Comfort
        </p>
        <div className="mt-2 flex items-baseline gap-4">
          <div>
            <span className="text-3xl font-semibold tracking-tight text-[#2B1D1B]">
              {summary.wheelchair_guests}
            </span>
            <span className="ml-1.5 text-xs text-[#6B544F]">wheelchair</span>
          </div>
          <div>
            <span className="text-2xl font-semibold tracking-tight text-[#2B1D1B]">
              {summary.elderly_guests}
            </span>
            <span className="ml-1.5 text-xs text-[#6B544F]">elderly</span>
          </div>
        </div>
        <p className="mt-2 text-xs text-[#6B544F]">
          {summary.accessible_tables} accessible tables ({summary.accessible_capacity}{" "}
          seats)
        </p>
      </div>

      <div className="rounded-xl border border-[#E7DDD0] bg-white p-5 shadow-sm">
        <p className="text-xs font-semibold uppercase tracking-wider text-[#7A635E]">
          Groups &amp; Conflicts
        </p>
        <div className="mt-2 flex items-baseline gap-4">
          <div>
            <span className="text-3xl font-semibold tracking-tight text-[#2B1D1B]">
              {summary.group_count}
            </span>
            <span className="ml-1.5 text-xs text-[#6B544F]">groups</span>
          </div>
          <div>
            <span className="text-2xl font-semibold tracking-tight text-[#6D1D3A]">
              {summary.conflict_count}
            </span>
            <span className="ml-1.5 text-xs text-[#6B544F]">conflicts</span>
          </div>
        </div>
        <p className="mt-2 text-xs text-[#6B544F]">
          Symmetric separation rules active
        </p>
      </div>
    </section>
  );
}
