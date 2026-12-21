import { expect, test } from "@playwright/test";

test.describe("Invoice Intelligence AI End-to-End Workflows", () => {
  test("queues an invoice, approves it and stages a simulated ERP receipt", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });

    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Operations Dashboard" })).toBeVisible();

    // Upload the PDF to exercise the queue. The built-in sample shortcut runs synchronously.
    await page.getByRole("link", { name: "Document Upload", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Document Upload", exact: true })).toBeVisible();

    await page.locator("input[type=file]").setInputFiles("../data/samples/invoices/sample_01_correct_digital.pdf");
    await page.getByRole("button", { name: /Process Batch/ }).click();
    await page.getByRole("link", { name: "Inspect & Review" }).click();
    await expect(page).toHaveURL(/\/review\//);
    await expect(page.locator("#field-invoice_number")).toHaveValue("INV-SMP-0001");

    // Approval and staging should produce separate audit events.
    await page.getByRole("button", { name: "Approve (Simulated)" }).click();
    await expect(page.getByText(/Simulated invoice processing approved/)).toBeVisible();

    await page.getByRole("button", { name: /Stage approved revision/ }).click();
    await expect(page.getByText(/Staged in simulated ERP/)).toBeVisible();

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

    await expect(page.getByText("ERP_STAGED_SIMULATED").first()).toBeVisible();
    expect(consoleErrors).toEqual([]);
  });
});
