/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { ReactNode } from "react";
import { useEffect } from "react";
// oxlint-disable-next-line import/no-unassigned-import
import "./print.css";

/** Dark colors would cover the paper with ink, so the page is printed in the light ones. */
const usePrintInLightColors = () => {
  useEffect(() => {
    const root = document.documentElement;
    let theme: string | null = null;
    const handleBeforePrint = () => {
      const current = root.getAttribute("data-theme");
      if (!current?.includes("dark")) return;
      theme = current;
      root.setAttribute("data-theme", "light");
    };
    const handleAfterPrint = () => {
      if (theme) root.setAttribute("data-theme", theme);
      theme = null;
    };
    window.addEventListener("beforeprint", handleBeforePrint);
    window.addEventListener("afterprint", handleAfterPrint);
    return () => {
      handleAfterPrint();
      window.removeEventListener("beforeprint", handleBeforePrint);
      window.removeEventListener("afterprint", handleAfterPrint);
    };
  }, []);
};

type Props = {
  title: string;
  /** The dates that the page is about. */
  period: string;
  /** What the page is limited to, such as one project. */
  filters?: string[];
  children: ReactNode;
};

/** A page of the planning. Printed, it has a heading instead of the sidebar and the toolbar. */
export function PrintArea(props: Props) {
  const { title, period, filters = [], children } = props;
  usePrintInLightColors();

  return (
    <div data-planning-print className="flex size-full flex-col overflow-hidden bg-surface-1">
      <div className="hidden pb-3 text-primary print:block">
        <p className="text-h5-semibold">{title}</p>
        <p className="text-body-sm-regular">{[period, ...filters].join(" · ")}</p>
      </div>
      {children}
    </div>
  );
}
