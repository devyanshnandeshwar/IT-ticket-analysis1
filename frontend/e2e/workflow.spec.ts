import { test, expect, type Page } from "@playwright/test";

async function createTicket(page: Page, mode = "assisted", clue = false) {
  await page.getByRole("button", { name: "New ticket", exact: true }).click();
  await page
    .getByLabel("Ticket title", { exact: true })
    .fill("VPN private sites unreachable");
  await page
    .getByLabel("Description and symptoms")
    .fill(
      clue
        ? "Private sites are unreachable. The profile still lists the previous gateway. VPN-201."
        : "Private sites are unreachable. VPN-201. The cause is not confirmed.",
    );
  await page
    .getByText("Additional details (optional)", { exact: true })
    .click();
  await page
    .getByLabel("Application", { exact: true })
    .fill("Corporate Workspace");
  await page.getByLabel("Application version", { exact: true }).fill("5.2");
  await page.getByLabel("Environment", { exact: true }).selectOption("prod");
  await page.getByLabel("Handling cohort").selectOption(mode);
  await page
    .getByRole("button", { name: "Create ticket", exact: true })
    .click();
  await expect(
    page.getByRole("heading", {
      name: "VPN private sites unreachable",
      exact: true,
    }),
  ).toBeVisible();
}

test("the hero opens the dashboard and a returning visitor can review an existing ticket", async ({
  page,
}) => {
  await page.goto("/");
  const hero = page.getByRole("heading", {
    level: 1,
    name: "Investigate support tickets",
  });
  await expect(hero).toBeVisible();
  await expect(
    page.getByRole("navigation", { name: "Workspace navigation" }),
  ).toHaveCount(0);
  await page
    .getByRole("button", { name: "Open ticket dashboard" })
    .press("Enter");
  await expect(page).toHaveURL(/\/workspace\/$/);
  await createTicket(page, "manual");

  await page.getByRole("link", { name: "Relay Home" }).locator("svg").click();
  await expect(page).toHaveURL((url) => url.pathname === "/");
  await page.reload();
  await expect(hero).toBeVisible();
  await page.getByRole("link", { name: "Continue to dashboard" }).click();
  await page
    .getByRole("button", { name: /VPN private sites unreachable/ })
    .click();
  await expect(
    page.getByRole("heading", { name: "VPN private sites unreachable" }),
  ).toBeVisible();
});

test("landing workflow explains each step with keyboard support and reduced motion", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  const flow = page.getByRole("region", { name: "Ticket workflow" });
  const intake = flow.getByRole("button", { name: "Log a ticket" });
  await expect(intake).toHaveAttribute("aria-pressed", "true");
  await intake.focus();
  await page.keyboard.press("Tab");
  const triage = flow.getByRole("button", { name: "Triage" });
  await expect(triage).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Suggest a category and priority" }),
  ).toBeVisible();

  for (const [label, explanation] of [
    ["Find evidence", "Find past incidents and approved guidance"],
    ["Analyst review", "Check the evidence before acting"],
    ["Record outcome", "Verify the fix and record it"],
    ["Log a ticket", "VPN connects, but private sites won’t load"],
  ]) {
    await flow.getByRole("button", { name: label }).click();
    await expect(flow.getByRole("button", { pressed: true })).toHaveText(label);
    await expect(
      page.getByRole("heading", { name: explanation }),
    ).toBeVisible();
  }
  await flow.getByRole("button", { name: "Triage" }).click();
  await expect(triage.locator("svg")).toHaveCSS("transition-duration", "0s");
  await expect(flow.locator(".flow-branch").first()).toHaveCSS(
    "transition-duration",
    "0s",
  );
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
});

test("assisted workflow: clarify, cite, give feedback, export, resolve and reopen", async ({
  page,
}) => {
  const consoleErrors: string[] = [];
  page.on("pageerror", (error) => consoleErrors.push(error.message));
  await page.goto("/");
  await page.getByRole("button", { name: "Open ticket dashboard" }).click();
  await expect(page).toHaveURL(/\/workspace\/$/);
  await createTicket(page);
  await page
    .getByRole("button", { name: "Analyze ticket", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Confirm the diagnostic clues" }),
  ).toBeVisible();
  await page.getByLabel("KB0001-W1:", { exact: false }).selectOption("yes");
  await page.getByRole("button", { name: "Analyze with answers" }).click();
  await expect(
    page
      .getByRole("heading", {
        name: "Import the approved gateway profile",
        exact: true,
      })
      .first(),
  ).toBeVisible();
  await expect(
    page.getByText("2. Import the approved gateway profile.", { exact: true }),
  ).toHaveCount(0);
  await expect(
    page
      .getByText("Import the approved gateway profile.", { exact: true })
      .first(),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Useful", exact: true })
    .first()
    .click();
  await expect(
    page.getByText("Feedback saved. Ticket resolution status is unchanged."),
  ).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export audit" }).click();
  expect((await download).suggestedFilename()).toMatch(/^audit-.*\.json$/);
  await page
    .getByLabel("Verification notes")
    .fill(
      "Confirmed a synthetic connection can reach the private test service.",
    );
  await page.getByRole("button", { name: "Mark verified resolution" }).click();
  await expect(
    page.getByRole("button", { name: "Reopen ticket", exact: true }),
  ).toBeVisible();
  await page
    .getByLabel("Reason for reopening")
    .fill("The synthetic test symptom returned on the next check.");
  await page
    .getByRole("button", { name: "Reopen ticket", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Mark verified resolution" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Resolution metrics", exact: true })
    .click();
  await expect(
    page.getByText("0 resolved in selected cohort", { exact: false }).first(),
  ).toBeVisible();
  await page.screenshot({
    path: "test-results/metrics-desktop.png",
    fullPage: true,
  });
  expect(consoleErrors).toEqual([]);
});

test("manual workflow and mobile layout support knowledge search without analysis", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "Open ticket dashboard" }).click();
  await createTicket(page, "manual");
  await expect(
    page.getByRole("button", { name: "Analyze ticket", exact: true }),
  ).toHaveCount(0);
  await page
    .getByRole("button", { name: "Knowledge search", exact: true })
    .click();
  await page
    .getByLabel("Search symptoms or error code")
    .fill("private sites previous gateway");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(
    page
      .getByRole("heading", {
        name: "Import the approved gateway profile",
        exact: true,
      })
      .first(),
  ).toBeVisible();
  const fits = await page.evaluate(
    () => document.documentElement.scrollWidth <= window.innerWidth,
  );
  expect(fits).toBe(true);
  await page.screenshot({
    path: "test-results/search-mobile.png",
    fullPage: true,
  });
});

test("classification review preserves the prediction and persists an analyst correction", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Open ticket dashboard" }).click();
  await createTicket(page);
  await page
    .getByRole("button", { name: "Analyze ticket", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Review classification", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("uncalibrated model self-report", { exact: true }),
  ).toBeVisible();
  await page
    .getByLabel("Classification decision", { exact: true })
    .selectOption("corrected");
  await page
    .getByLabel("Correct category and subcategory")
    .selectOption("Network/Wireless");
  await page
    .getByLabel("Classification review note")
    .fill("Analyst verified the wireless connection is the affected service.");
  await page
    .getByRole("button", { name: "Save classification review" })
    .click();
  await expect(
    page.getByText("Classification review saved.", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Latest analyst decision: corrected"),
  ).toBeVisible();
  await expect(
    page.getByRole("paragraph").filter({ hasText: /^Network \/ Wireless$/ }),
  ).toBeVisible();
  await expect(page.getByText("VPN", { exact: true }).first()).toBeVisible();
  const auditPromise = page.waitForResponse((r) => r.url().endsWith("/audit"));
  await page.getByRole("button", { name: "Export audit" }).click();
  const audit = await (await auditPromise).json();
  expect(audit.analysis.classification.subcategory).toBe("VPN");
  expect(audit.analysis.classification.confidence_kind).toBe(
    "uncalibrated model self-report",
  );
  expect(audit.analysis.classification.requires_review).toBe(true);
  expect(audit.analysis.classification.automatic_accepted).toBe(false);
  expect(
    audit.feedback.find(
      (f: { decision?: string }) => f.decision === "corrected",
    ).confirmed_classification.subcategory,
  ).toBe("Wireless");
  expect(audit.ticket.resolved_at).toBeNull();
  await page.reload();
  await page
    .getByRole("button", {
      name: "VPN private sites unreachable",
      exact: false,
    })
    .first()
    .click();
  await expect(
    page.getByText("Latest analyst decision: corrected"),
  ).toBeVisible();
  await page.screenshot({
    path: "test-results/classification-review-desktop.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: "test-results/classification-review-mobile.png",
    fullPage: true,
  });
});

test("minimal intake needs no severity input and context can confirm priority later", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Open ticket dashboard" }).click();
  await page.getByRole("button", { name: "New ticket", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Required details" }),
  ).toBeVisible();
  await expect(page.locator("input[required], textarea[required]")).toHaveCount(
    2,
  );
  await expect(
    page.locator('[name="priority"], [name="impact"], [name="urgency"]'),
  ).toHaveCount(0);
  await expect(
    page.getByLabel("Application", { exact: true }),
  ).not.toBeVisible();
  await page
    .getByLabel("Ticket title", { exact: true })
    .fill("VPN triage intake");
  await page
    .getByLabel("Description and symptoms")
    .fill("VPN connection fails with error 809.");
  const created = page.waitForRequest(
    (request) =>
      request.method() === "POST" && request.url().endsWith("/api/v1/tickets"),
  );
  await page
    .getByRole("button", { name: "Create ticket", exact: true })
    .click();
  const payload = (await created).postDataJSON();
  expect(payload).not.toHaveProperty("impact");
  expect(payload).not.toHaveProperty("urgency");
  expect(payload).not.toHaveProperty("priority");
  await page
    .getByRole("button", { name: "Analyze ticket", exact: true })
    .click();
  await expect(
    page.getByText("Needs more information", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText(
      "Who is affected, how many people, and which business activity is blocked?",
      { exact: true },
    ),
  ).toBeVisible();
  await page.getByText("Update incident context", { exact: true }).click();
  await page
    .getByLabel("Business context for triage")
    .fill("One analyst is affected and can use a workaround until tomorrow.");
  await page.getByLabel("Confirmed impact").selectOption("low");
  await page.getByLabel("Confirmed urgency").selectOption("medium");
  await page.getByRole("button", { name: "Save context", exact: true }).click();
  await page
    .getByRole("button", { name: "Analyze ticket", exact: true })
    .click();
  await expect(page.getByText("P4", { exact: true })).toBeVisible();
  await expect(
    page.getByText(
      "P4 from low impact and medium urgency. Uses confirmed incident context.",
      { exact: true },
    ),
  ).toBeVisible();
});

test("ticket intake shows supported categories and vague analysis withholds advice", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Open ticket dashboard" }).click();
  await page.getByRole("button", { name: "New ticket", exact: true }).click();
  const topics = page.getByRole("region", { name: "Supported IT categories" });
  await expect(topics).toBeVisible();
  await expect(
    topics.getByText("VPN, Wireless, Name resolution"),
  ).toBeVisible();
  await expect(
    topics.getByText("Payroll evidence is restricted", { exact: false }),
  ).toBeVisible();
  const hint = page.getByLabel("Category (optional)", { exact: true });
  await expect(hint).toHaveValue("");
  await hint.selectOption("Platform");
  await page.getByLabel("Ticket title").fill("My computer cant eat pizza");
  await page.getByLabel("Description and symptoms").fill("It can’t eat pizza.");
  await page
    .getByRole("button", { name: "Create ticket", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Analyze ticket", exact: true })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: "Unsupported request" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Suggested resolution paths" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: "Retrieved evidence" }),
  ).toHaveCount(0);
});

test("shared budget updates in an idle workspace without reloading", async ({
  page,
  context,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Open ticket dashboard" }).click();
  const bar = page.getByRole("progressbar", {
    name: "Daily token budget used",
  });
  await expect(bar).toBeVisible();
  const before = Number(await bar.getAttribute("value"));
  const other = await context.newPage();
  await other.goto("/workspace/");
  await createTicket(other);
  await other
    .getByRole("button", { name: "Analyze ticket", exact: true })
    .click();
  await expect(bar).toHaveAttribute("value", String(before + 10), {
    timeout: 10000,
  });
  await expect(page.getByText("AI · test-model")).toBeVisible();
});

test("session ticket filters find a matching incident on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "Open ticket dashboard" }).click();
  await createTicket(page, "manual");
  await page.getByRole("button", { name: "Show full queue" }).click();

  const queue = page.getByRole("region", { name: /Session tickets/ });
  const status = queue.getByLabel("Ticket status");
  const search = queue.getByRole("searchbox", { name: "Search tickets" });
  const ticket = queue.getByRole("button", { name: /VPN private sites unreachable/ });
  await status.selectOption("resolved");
  await expect(queue.getByRole("status")).toHaveText("No tickets match your filters.");
  await status.selectOption("open");
  await expect(ticket).toBeVisible();
  await search.fill("unknown incident");
  await expect(ticket).toHaveCount(0);
  await search.fill("vpn-201");
  await ticket.press("Enter");
  await expect(page.getByRole("heading", { name: "VPN private sites unreachable" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
});

test("switching outcomes discards a delayed metrics response", async ({ page }) => {
  const delayed = Promise.withResolvers<void>();
  const requested = Promise.withResolvers<void>();
  await page.route("**/api/v1/metrics?simulated=true", async (route) => {
    requested.resolve();
    await delayed.promise;
    await route.continue();
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Open ticket dashboard" }).click();
  await page.getByRole("button", { name: "Resolution metrics" }).click();
  await requested.promise;
  const refresh = page.getByRole("button", { name: "Refresh metrics" });
  await page.getByRole("checkbox", { name: "Show simulated outcomes" }).uncheck();
  delayed.resolve();
  await expect(refresh).toBeEnabled();
  await expect(page.getByText("Simulated outcomes are selected.", { exact: false })).toHaveCount(0);
  await refresh.click();
  await expect(page.getByText("Only outcomes marked as observed", { exact: false })).toBeVisible();
});
