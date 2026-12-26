/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { KeyboardEvent } from "react";
import { useRef, useState } from "react";
// plane imports
import { Button } from "@makeplane/propel/components/button";
import { InputField } from "@makeplane/propel/components/input-field";
import { Popover, PopoverContent, PopoverTrigger } from "@makeplane/propel/components/popover";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { ClockOutline } from "@makeplane/propel/icons";
import type { SelectVariant } from "@plane/blocks/select";
import { SelectTriggerChrome, splitSelectVariant } from "@plane/blocks/select";
import { useTranslation } from "@plane/i18n";
import { HOURS_STEP, MAX_ESTIMATED_HOURS, parseEstimatedHours } from "@plane/services";
import { cn } from "@plane/utils";
// components
import { usePlanningFormat } from "@/components/planning/use-planning-format";

type Props = {
  value: number | null | undefined;
  onChange: (hours: number | null) => void;
  variant: SelectVariant;
  /** Calls `onChange` while typing. Otherwise only once, when the field closes, and Escape discards the change. */
  isLive?: boolean;
  disabled?: boolean;
  /** Shown while there are no hours. The name of the field, when it is left out. */
  placeholder?: string;
  className?: string;
  tabIndex?: number;
  testId?: string;
  showTooltip?: boolean;
  onClose?: () => void;
  side?: "left";
  align?: "start";
};

const getText = (value: number | null | undefined) => (value ? String(value) : "");

/** How many hours a work item takes, as a button that opens a field. */
export function EstimatedHoursSelect(props: Props) {
  const {
    value,
    onChange,
    variant,
    isLive = false,
    disabled = false,
    placeholder,
    className,
    tabIndex,
    testId,
    showTooltip = true,
    onClose,
    side,
    align = "start",
  } = props;
  // states
  const [isOpen, setIsOpen] = useState(false);
  const [text, setText] = useState("");
  // refs
  const inputRef = useRef<HTMLInputElement>(null);
  // plane hooks
  const { t } = useTranslation();
  // hooks
  const format = usePlanningFormat();
  // derived values
  const name = t("issue.hours.label");
  const label = value ? format.hours(value) : (placeholder ?? name);
  const typed = parseEstimatedHours(text);
  const error = typed === undefined ? t("issue.hours.invalid", { max: format.number(MAX_ESTIMATED_HOURS) }) : undefined;

  const change = (hours: number | null) => {
    if (hours !== (value ?? null)) onChange(hours);
  };

  const close = () => {
    setIsOpen(false);
    onClose?.();
  };

  const handleOpenChange = (open: boolean, details: { reason: string }) => {
    if (open) {
      setText(getText(value));
      setIsOpen(true);
      return;
    }
    // what is not valid is not saved, and the button shows the hours that are
    if (!isLive && details.reason !== "escape-key" && typed !== undefined) change(typed);
    close();
  };

  const handleType = (next: string) => {
    setText(next);
    const hours = parseEstimatedHours(next);
    if (isLive && hours !== undefined) change(hours);
  };

  const submit = () => {
    if (typed === undefined) return;
    change(typed);
    close();
  };

  const handleKeyDown = (event: KeyboardEvent) => {
    // the popover belongs to a row, a table or a form, which have their own keys
    if (event.key !== "Escape" && event.key !== "Tab") event.stopPropagation();
    if (event.key !== "Enter" || event.target !== inputRef.current || event.nativeEvent.isComposing) return;
    event.preventDefault();
    submit();
  };

  const trigger = (
    <PopoverTrigger
      disabled={disabled}
      data-testid={testId}
      render={
        <SelectTriggerChrome
          variant={variant}
          isActive={isOpen}
          className={className}
          prependIcon={<ClockOutline />}
          isEmpty={!value}
          tabIndex={tabIndex}
          aria-label={value ? format.labelled(name, label) : name}
        >
          <span className="min-w-0 grow truncate text-left">{label}</span>
        </SelectTriggerChrome>
      }
    />
  );

  return (
    <Popover open={isOpen} onOpenChange={handleOpenChange}>
      {showTooltip ? (
        <Tooltip label={value ? format.labelled(name, label) : name}>
          <span
            className={cn(
              "flex h-full max-w-full min-w-0 items-center",
              splitSelectVariant(variant).isSelectKind && "w-full"
            )}
          >
            {trigger}
          </span>
        </Tooltip>
      ) : (
        trigger
      )}
      <PopoverContent variant="rich" side={side} align={align} initialFocus={inputRef}>
        <div role="presentation" className="flex w-64 max-w-full flex-col gap-3" onKeyDown={handleKeyDown}>
          <InputField
            ref={inputRef}
            size="lg"
            orientation="vertical"
            label={name}
            hint={t("issue.hours.hint")}
            error={error}
            inputMode="decimal"
            autoComplete="off"
            placeholder={String(HOURS_STEP)}
            value={text}
            onChange={(event) => handleType(event.target.value)}
          />
          <div className="flex justify-end gap-2">
            {value ? (
              <Button
                variant="ghost"
                size="sm"
                stretch="auto"
                label={t("common.clear")}
                onClick={() => {
                  change(null);
                  close();
                }}
              />
            ) : null}
            <Button
              variant="primary"
              size="sm"
              stretch="auto"
              label={t("common.done")}
              onClick={submit}
              disabled={typed === undefined}
            />
          </div>
        </div>
      </PopoverContent>
    </Popover>
  );
}
