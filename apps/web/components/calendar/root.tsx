/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useState } from "react";
// plane imports
import { Banner } from "@makeplane/propel/components/banner";
import { Button } from "@makeplane/propel/components/button";
import { Loader } from "@plane/blocks/skeleton";
import { useTranslation } from "@plane/i18n";
import { getYearRange, toPlainDate } from "@plane/services";
// hooks
import { getPlanningErrorMessage } from "@/hooks/use-planning";
import { useWorkCalendar } from "@/hooks/use-work-calendar";
// local imports
import { CalendarDays } from "./days";
import { WorkingTimeForm } from "./working-time-form";
import { WorkingTimeSummary } from "./working-time-summary";

type Props = {
  workspaceSlug: string;
  /** Otherwise the calendar can only be read. */
  canEdit: boolean;
};

/** When the workspace works: the ordinary week, and the days that differ from it. */
export function WorkCalendarRoot(props: Props) {
  const { workspaceSlug, canEdit } = props;
  // states
  const [year, setYear] = useState(() => Number(toPlainDate(new Date()).slice(0, 4)));
  // plane hooks
  const { t } = useTranslation();
  // data
  const { data: calendar, error, isLoading, mutate } = useWorkCalendar(workspaceSlug, getYearRange(year));

  const loadError = error ? (
    <Banner
      placement="inline"
      variant="danger"
      title={t("calendar.load_error")}
      description={getPlanningErrorMessage(error)}
      actions={
        <Button variant="secondary" size="md" stretch="auto" label={t("common.retry")} onClick={() => void mutate()} />
      }
    />
  ) : null;

  if (!calendar && loadError) return loadError;
  if (!calendar)
    return (
      <Loader className="flex flex-col gap-4">
        <Loader.Item height="200px" />
        <Loader.Item height="200px" />
      </Loader>
    );

  return (
    <>
      {canEdit ? (
        <WorkingTimeForm workspaceSlug={workspaceSlug} calendar={calendar} />
      ) : (
        <WorkingTimeSummary calendar={calendar} />
      )}
      <CalendarDays
        workspaceSlug={workspaceSlug}
        canEdit={canEdit}
        year={year}
        onYearChange={setYear}
        // while another year loads, these are still the days of the previous one
        days={isLoading ? undefined : calendar.days}
        loadError={loadError}
      />
    </>
  );
}
