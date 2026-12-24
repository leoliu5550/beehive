/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { GOD_MODE_URL } from "@plane/constants";
import { useTranslation } from "@plane/i18n";
// assets
import notReadyImage from "@/app/assets/instance/not-ready.webp?url";
// layouts
import DefaultLayout from "@/layouts/default-layout";
import { BeehiveLogo } from "@plane/blocks/brand";
import { Button } from "@makeplane/propel/components/button";

export function InstanceNotReady() {
  // plane hooks
  const { t } = useTranslation();

  return (
    <DefaultLayout>
      <div className="relative z-10 flex h-screen w-screen overflow-hidden">
        {/* Main content */}
        <div className="flex h-full w-full flex-col items-center px-8 pt-6 pb-10">
          <div className="sticky top-0 flex w-full shrink-0 items-center justify-between gap-6">
            <BeehiveLogo variant="logo" className="h-20" />
          </div>
          <div className="flex h-full w-full flex-col items-center justify-center gap-7">
            <div className="flex flex-col items-center gap-8">
              <img
                src={notReadyImage}
                alt=""
                width={590}
                height={275}
                className="h-auto w-full max-w-147.5 rounded-xl border border-subtle"
              />
              <div className="flex max-w-124 flex-col items-center gap-3">
                <h1 className="text-h2-semibold text-primary">{t("instance.not_ready.title")}</h1>
                <p className="text-center text-body-md-regular text-secondary">{t("instance.not_ready.description")}</p>
              </div>
            </div>
            <div className="w-72">
              <Button
                variant="primary"
                size="lg"
                stretch="full"
                nativeButton={false}
                render={<a href={GOD_MODE_URL}>{t("home.empty.create_project.cta")}</a>}
                label={t("home.empty.create_project.cta")}
              />
            </div>
          </div>
        </div>
      </div>
    </DefaultLayout>
  );
}
