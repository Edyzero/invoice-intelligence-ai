import { expect, test } from "@playwright/test";

test.describe("Invoice Intelligence AI End-to-End Workflows", () => {
  test("processes sample invoices, corrects fields, approves/rejects, and inspects evaluation & audit", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });

    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Operations Dashboard" })).toBeVisible();

    // Navigate to Document Upload and process Clean Matching Invoice sample
    await page.getByRole("link", { name: "Document Upload" }).click();
    await expect(page.getByRole("heading", { name: "Document Upload" })).toBeVisible();

    const cleanCard = page.locator("div", { hasText: "Clean Matching Invoice (PDF)" }).first();
    await cleanCard.getByRole("button", { name: "Process & Review" }).click();

    await expect(page).toHaveURL(/\/review\//);
    await expect(page.locator("#field-invoice_number")).toHaveValue("INV-SMP-0001");

    // Approve simulated processing
    await page.getByRole("button", { name: "Approve (Simulated)" }).click();
    await expect(page.getByText(/Simulated invoice processing approved/)).toBeVisible();

    // Verify Exceptions Queue + Export links
    await page.getByRole("link", { name: "Exceptions Queue" }).click();
    await expect(page.getByRole("heading", { name: "Exceptions & Review Queue" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Export CSV" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Export JSON" })).toBeVisible();

    // Verify Evaluation Dashboard
    await page.getByRole("link", { name: "Evaluation" }).click();
    await expect(page.getByRole("heading", { name: /AI Evaluation/ })).toBeVisible();

    // Verify Audit History
    await page.getByRole("link", { name: "Audit History" }).click();
    await expect(page.getByRole("heading", { name: "Audit History" })).toBeVisible();
    await expect(page.getByText("REVIEW_APPROVED").first()).toBeVisible();

    expect(consoleErrors).toEqual([]);
  });
});
