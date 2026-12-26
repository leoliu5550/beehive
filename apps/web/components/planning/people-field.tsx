/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
import { observer } from "mobx-react";
// plane imports
import { Badge } from "@makeplane/propel/components/badge";
import { Banner } from "@makeplane/propel/components/banner";
import { Icon } from "@makeplane/propel/components/icon";
import { InputField } from "@makeplane/propel/components/input-field";
import { RadioGroupField, RadioGroupFieldOption } from "@makeplane/propel/components/radio-group-field";
import { SearchOutline, TickOutline, WarningTriangleOutline } from "@makeplane/propel/icons";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import type { TBookingAvailability } from "@plane/types";
import { cn } from "@plane/utils";
// hooks
import { getPlanningErrorMessage } from "@/hooks/use-planning";
// local imports
import { ConflictDays } from "./conflict-days";
import { usePersonName } from "./person-name";
import type { TBookingForm } from "./use-booking-form";
import { usePlanningFormat } from "./use-planning-format";

const LATER = "later";
const SEARCH_FROM = 8;
/** Of people who are not chosen, so that the list stays short. */
const SHOWN_CONFLICTS = 2;

type AvailabilityProps = {
  person: TBookingAvailability;
  isChosen: boolean;
  form: TBookingForm;
};

/** Whether a person has time for the booking, and what takes it. */
function Availability(props: AvailabilityProps) {
  const { person, isChosen, form } = props;
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  // derived values
  // available without any hours: all of the days are days off, which says nothing about the person
  const isTimeCompared = form.isTimeCompared && !(person.is_available && person.free_hours_min === 0);
  const hasConflicts = isTimeCompared && !person.is_available;

  return (
    <span className="flex flex-col items-start gap-1 pt-0.5">
      {form.isForSystemEngineer && person.is_system_engineer && (
        <Badge variant="info" size="sm" label={t("project_role_details.system_engineer.title")} />
      )}
      {isTimeCompared && (
        <span className="flex flex-wrap items-center gap-2">
          {person.is_available ? (
            <Badge
              variant="success"
              size="sm"
              startIcon={<Icon icon={TickOutline} />}
              label={t("planning.form.available")}
            />
          ) : (
            <Badge
              variant="danger"
              size="sm"
              startIcon={<Icon icon={WarningTriangleOutline} />}
              label={t("planning.form.unavailable")}
            />
          )}
          {person.is_available && (
            <span>{t("planning.form.hours_left", { hours: format.number(person.free_hours_min) })}</span>
          )}
        </span>
      )}
      {hasConflicts && (
        <ConflictDays
          conflicts={person.conflicts}
          count={person.conflict_count}
          schedule={form.payload}
          calendar={form.calendar}
          max={isChosen ? undefined : SHOWN_CONFLICTS}
        />
      )}
      {!hasConflicts && person.absent.length > 0 && (
        <span>{format.labelled(t("absence.title"), format.list(person.absent.map(format.absence)))}</span>
      )}
      {!hasConflicts && person.taken.length > 0 && (
        <span>
          {t("planning.form.also_planned", {
            items: format.list(
              person.taken.map((taken) =>
                [
                  format.project(taken),
                  format.weekdays(taken.weekdays),
                  taken.is_overtime ? format.overtime(taken.hours_per_day) : format.hours(taken.hours_per_day),
                ].join(" ")
              )
            ),
          })}
        </span>
      )}
    </span>
  );
}

type Props = {
  form: TBookingForm;
};

/** Picks who does the work, with those who have time first. */
export const BookingPeopleField = observer(function BookingPeopleField(props: Props) {
  const { form } = props;
  // states
  const [query, setQuery] = useState("");
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const getPersonName = usePersonName();
  // derived values
  const canAssignLater = form.mode !== "assign";
  const people = (form.isScheduleValid && form.draft.projectId ? (form.people ?? []) : [])
    .map((person) => ({ person, name: getPersonName(person.member_id) }))
    // oxlint-disable-next-line unicorn/no-array-sort
    .sort(
      (a, b) =>
        (form.isForSystemEngineer && Number(b.person.is_system_engineer) - Number(a.person.is_system_engineer)) ||
        (form.isTimeCompared &&
          (Number(b.person.is_available) - Number(a.person.is_available) ||
            b.person.free_hours_min - a.person.free_hours_min)) ||
        a.name.localeCompare(b.name)
    );
  const search = query.trim().toLowerCase();
  const isChosen = (memberId: string) => memberId === form.draft.memberId;
  const isMatch = (name: string) => name.toLowerCase().includes(search);
  // the chosen person stays, since the list tells what is wrong with the choice
  const found = people.filter(({ person, name }) => isMatch(name) || isChosen(person.member_id));

  const renderState = () => {
    if (!form.draft.projectId)
      return <p className="text-body-xs-regular text-tertiary">{t("planning.problems.project_missing")}</p>;
    if (!form.isScheduleValid)
      return <p className="text-body-xs-regular text-tertiary">{t("planning.form.incomplete")}</p>;
    if (form.peopleError)
      return (
        <Banner
          placement="inline"
          variant="danger"
          title={t("planning.load_error")}
          description={getPlanningErrorMessage(form.peopleError)}
        />
      );
    if (people.length === 0)
      return form.isChecking ? (
        <Loader className="flex flex-col gap-3">
          <Loader.Item height="40px" />
          <Loader.Item height="40px" />
          <Loader.Item height="40px" />
        </Loader>
      ) : (
        <p className="text-body-xs-regular text-tertiary">{t("planning.form.no_people")}</p>
      );
    if (!people.some(({ name }) => isMatch(name)))
      return <p className="text-body-xs-regular text-tertiary">{t("common.search.no_matching_results")}</p>;
    return null;
  };

  return (
    <div className="flex min-w-0 flex-col gap-3">
      {people.length >= SEARCH_FROM && (
        <InputField
          size="lg"
          orientation="vertical"
          type="search"
          aria-label={t("planning.form.search")}
          placeholder={t("planning.form.search")}
          startIcon={<Icon icon={SearchOutline} />}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      )}
      <div className={cn("transition-opacity", { "opacity-60": form.isChecking })} aria-busy={form.isChecking}>
        <RadioGroupField<string>
          name="booking-person"
          size="lg"
          density="comfortable"
          label={t("planning.form.who")}
          value={form.draft.memberId ?? (canAssignLater ? LATER : "")}
          onValueChange={(value) => form.update({ memberId: value === LATER ? null : value })}
          disabled={form.isSubmitting}
        >
          {canAssignLater && (
            <RadioGroupFieldOption
              value={LATER}
              label={t("planning.form.later")}
              description={t("planning.form.later_description")}
            />
          )}
          {found.map(({ person, name }) => (
            <RadioGroupFieldOption
              key={person.member_id}
              value={person.member_id}
              label={name}
              description={<Availability person={person} isChosen={isChosen(person.member_id)} form={form} />}
            />
          ))}
        </RadioGroupField>
      </div>
      {renderState()}
    </div>
  );
});
