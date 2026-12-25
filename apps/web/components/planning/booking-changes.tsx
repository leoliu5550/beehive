/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

// plane imports
import { useTranslation } from "@plane/i18n";
import type { TResourceBooking, TResourceBookingPayload, TResourceBookingUpdatePayload } from "@plane/types";
// local imports
import { usePersonName } from "./person-name";
import { usePlanningFormat } from "./use-planning-format";

const getChange = (from: string, to: string) => `${from} → ${to}`;

type Props = {
  booking: TResourceBooking;
  draft: TResourceBookingPayload;
  changes: TResourceBookingUpdatePayload;
};

/** What saving will change, from what to what. */
export function BookingChanges(props: Props) {
  const { booking, draft, changes } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  const getPersonName = usePersonName();

  const getPerson = (id: string | null) => (id ? getPersonName(id) : t("planning.open_position"));
  const getText = (text: string) => text || t("planning.form.empty_value");
  const lines: string[] = [];
  if ("member_id" in changes)
    lines.push(
      format.labelled(t("planning.person"), getChange(getPerson(booking.member_id), getPerson(draft.member_id)))
    );
  if ("start_date" in changes || "end_date" in changes) {
    const to =
      draft.start_date && draft.end_date
        ? format.range({ from: draft.start_date, to: draft.end_date })
        : t("planning.form.empty_value");
    const from = format.range({ from: booking.start_date, to: booking.end_date });
    lines.push(format.labelled(t("planning.form.dates"), getChange(from, to)));
  }
  if ("weekdays" in changes)
    lines.push(
      format.labelled(
        t("planning.form.weekdays"),
        getChange(format.weekdays(booking.weekdays), getText(format.weekdays(draft.weekdays)))
      )
    );
  if ("hours_per_day" in changes && Number.isFinite(draft.hours_per_day))
    lines.push(
      t("planning.hours_per_day", {
        hours: getChange(format.number(booking.hours_per_day), format.number(draft.hours_per_day)),
      })
    );
  if ("is_overtime" in changes)
    lines.push(
      booking.is_overtime
        ? getChange(t("planning.overtime"), t("planning.ordinary"))
        : getChange(t("planning.ordinary"), t("planning.overtime"))
    );
  if ("title" in changes)
    lines.push(format.labelled(t("planning.form.title"), getChange(getText(booking.title), getText(draft.title))));
  if ("note" in changes) lines.push(t("planning.form.note_changed"));

  if (lines.length === 0) return null;
  return (
    <section className="rounded-lg border border-subtle bg-layer-1 px-3 py-2">
      <h3 className="text-body-xs-semibold text-secondary">{t("planning.form.changes")}</h3>
      <ul className="flex flex-col text-body-xs-regular break-words text-primary">
        {lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </section>
  );
}
