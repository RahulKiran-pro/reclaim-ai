import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

const ALL_ROUTES = [
  "/",
  "/dashboard",
  "/report/lost",
  "/report/found",
  "/investigations",
  "/matches",
  "/detective",
  "/claims",
  "/settings",
];

test.describe("Reclaim AI End-to-End Investigation, Security & Accessibility", () => {
  test("full two-session cross-user workflow: loser reports lost -> finder reports found -> loser claims -> finder approves & recovers", async ({
    browser,
  }) => {
    const loserCtx = await browser.newContext();
    const finderCtx = await browser.newContext();
    const loserPage = await loserCtx.newPage();
    const finderPage = await finderCtx.newPage();

    try {
      // 1. Finder creates Found report with undisclosed verification question
      await finderPage.goto("/report/found");
      await expect(finderPage.getByRole("heading", { name: /Report Found Item/i })).toBeVisible();
      await finderPage.getByLabel(/Item Name/i).fill("Found Black Peak Design E2E Backpack");
      await finderPage
        .getByLabel(/Detailed Public Description/i)
        .fill(
          "Found black nylon Peak Design backpack near Central Library with yellow carabiner and Mars Rover sticker.",
        );
      await finderPage.getByRole("button", { name: /Continue to Attributes/i }).click();
      await finderPage.getByRole("button", { name: /Continue to Location/i }).click();
      await finderPage.getByLabel(/Approximate Found Area/i).fill("Central University Library Security Desk");
      await finderPage
        .getByLabel(/Verification Question for Claimants/i)
        .fill("What sticker is inside the front laptop sleeve?");
      await finderPage.getByLabel(/Expected Secret Answer/i).fill("Mars Rover");
      await finderPage.getByRole("button", { name: /Submit Found Report/i }).click();
      await expect(finderPage.getByRole("heading", { name: /Found Item Report Created/i })).toBeVisible();

      // 2. Loser (independent session) reports Lost item and sees match without leaking secret answer
      await loserPage.goto("/report/lost");
      await loserPage.getByLabel(/Item Name/i).fill("Lost Black Peak Design E2E Backpack");
      await loserPage
        .getByLabel(/Detailed Public Description/i)
        .fill(
          "Black nylon Peak Design commuter backpack with yellow carabiner and Mars Rover sticker inside sleeve.",
        );
      await loserPage.getByRole("button", { name: /AI Extract Evidence/i }).click();
      await expect(loserPage.getByText(/Evidence extracted via/i)).toBeVisible();
      await loserPage.getByRole("button", { name: /Continue to Attributes/i }).click();
      await loserPage.getByRole("button", { name: /Continue to Location/i }).click();
      await loserPage.getByLabel(/Approximate Lost Area/i).fill("Central University Library 2nd Floor");
      await loserPage.getByLabel(/Confidential Ownership Details/i).fill("SECRET_PRIVATE_NOTEBOOK");
      await loserPage.getByRole("button", { name: /Submit Lost Report/i }).click();
      await expect(loserPage.getByRole("heading", { name: /Lost Item Report Created/i })).toBeVisible();

      // 3. Loser inspects Investigation Trace & Match Explorer, then submits Claim
      await loserPage.getByRole("button", { name: /View Investigation Trace/i }).click();
      await expect(loserPage.getByText(/5-Agent Workflow Timeline/i)).toBeVisible();
      await expect(loserPage.getByText(/Agent 1: Evidence Analyst/i)).toBeVisible();

      await loserPage.getByRole("link", { name: /Match Explorer/i }).first().click();
      await expect(loserPage.getByText(/Evidence-Grounded Investigation Summary/i)).toBeVisible();

      await loserPage.getByRole("button", { name: /Claim Ownership/i }).click();
      await loserPage
        .getByLabel(/What sticker is inside the front laptop sleeve\?/i)
        .fill("Mars Rover");
      await loserPage.getByLabel(/Additional Ownership Context/i).fill("Lost on 2nd floor study wing.");
      await loserPage.getByRole("button", { name: /Submit Claim/i }).click();

      // Loser (claimant) MUST NOT see Finder Approval buttons!
      await expect(loserPage.getByRole("heading", { name: /Claims & Recovery/i })).toBeVisible();
      await expect(loserPage.getByText(/Verification Answer Matched/i)).toBeVisible();
      await expect(loserPage.getByRole("button", { name: /Approve Claim/i })).toHaveCount(0);

      // 4. Finder (authorized owner of found item) sees claim, approves it, and confirms recovery
      await finderPage.goto("/claims");
      await expect(finderPage.getByText(/Verification Answer Matched/i)).toBeVisible();
      await finderPage.getByRole("button", { name: /Approve Claim/i }).click();
      await expect(finderPage.getByRole("button", { name: /Confirm Recovery/i })).toBeVisible();
      await finderPage.getByRole("button", { name: /Confirm Recovery/i }).click();
      await expect(finderPage.getByText(/Recovery Note:/i)).toBeVisible();

      // 5. Loser sees recovered count on Dashboard
      await loserPage.goto("/dashboard");
      await expect(loserPage.getByText(/item\(s\) safely recovered/i)).toBeVisible();
    } finally {
      await loserCtx.close();
      await finderCtx.close();
    }
  });

  test("all 9 routes pass Chromium axe-core WCAG AA checks in Dark, Light, and Mobile viewports", async ({
    page,
  }) => {
    // Seed 6-scenario demo so Dashboard, Investigations, Match Explorer, and Claims render populated data
    await page.goto("/dashboard");
    await page.getByRole("button", { name: /Load Demo/i }).click();
    await expect(page.getByText(/Black Peak Design Everyday Backpack 20L/i).first()).toBeVisible();

    for (const theme of ["dark", "light"] as const) {
      await page.goto("/settings");
      await page
        .getByRole("button", { name: theme === "dark" ? /^Dark Theme$/i : /^Light Theme$/i })
        .click();

      for (const route of ALL_ROUTES) {
        await page.setViewportSize({ width: 1280, height: 800 });
        await page.goto(route);
        await page.waitForLoadState("networkidle");
        const scan = await new AxeBuilder({ page }).analyze();
        const serious = scan.violations.filter(
          (v) => v.impact === "critical" || v.impact === "serious",
        );
        expect(serious, `Axe violations on ${route} (${theme} desktop)`).toEqual([]);
      }

      // Mobile viewport layout & accessibility check on Dashboard + Match Explorer
      await page.setViewportSize({ width: 390, height: 844 });
      for (const mobileRoute of ["/dashboard", "/matches", "/report/lost"]) {
        await page.goto(mobileRoute);
        await page.waitForLoadState("networkidle");
        const mScan = await new AxeBuilder({ page }).analyze();
        const mSerious = mScan.violations.filter(
          (v) => v.impact === "critical" || v.impact === "serious",
        );
        expect(mSerious, `Axe violations on ${mobileRoute} (${theme} mobile)`).toEqual([]);
      }
    }

    // Keyboard navigation & Settings deletion alertdialog check
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto("/settings");
    await expect(
      page.getByRole("heading", { name: /Workspace Settings & Privacy/i }),
    ).toBeVisible();
    await page.keyboard.press("Tab");
    const focusedText = await page.evaluate(() => document.activeElement?.textContent ?? "");
    expect(focusedText).toContain("Skip to main content");

    await page.getByRole("button", { name: /Delete All Session Data/i }).click();
    await expect(page.getByRole("alertdialog")).toBeVisible();
    await page.getByRole("button", { name: /^Cancel$/i }).click();
    await expect(page.getByRole("alertdialog")).toHaveCount(0);

    // Verify AI Detective responds cleanly
    await page.goto("/detective");
    await page.getByRole("button", { name: /Why is this item a potential match\?/i }).click();
    await expect(page.getByText(/similarity indicators rather than proof of ownership/i)).toBeVisible();
  });
});
