---
name: xpp-ui-test
description: Check Dynamics 365 Finance and Operations changes in the real web client with Playwright. Open a form by menu item with an Entra token as a bearer header (no password, no MFA prompt; verified on a 10.0.46 dev VM), read its grid and fields, check lookups show codes instead of RecIds, click actions and read the infolog. Use after changing forms, form extensions, menu items, lookups or anything a user clicks through, and to reproduce bugs reported as click paths.
argument-hint: "[menu item or form] [what to check]"
---

# UI checks in the F&O web client

**Status: verified on a 10.0.46 dev VM** (platform 7.0.7778.29, 2026-12-10) with a **headless Playwright script** on a Linux agent box: it opened a form by menu item, waited for the grid, and read the column headers and rows in **12–14 s**, signed in by an Entra token sent as a bearer header. The Playwright **MCP** route (a signed-in browser profile) is still not run. **On a UDE the bearer header doesn't sign in** (10.0.49, 2026-12-11): the web client answers every request with a redirect to Entra's sign-in page, while OData accepts the same token. Keep UI checks on a dev VM until a UI-test account exists; `fno-ude` lists what that account needs.

Task Recorder stopped working on cloud-hosted environments in January 2026, and RSAT is unsupported after May 2027. Playwright is the route for both checks and repeatable click paths.

## Sign-in: a bearer token, no browser login

Send an Entra access token for the environment as `Authorization: Bearer <token>` on every request **to the environment's origin**, and only there: the web client also calls other hosts (CDNs, telemetry), and whoever receives the token can call F&O as that user until it expires. F&O accepts it for the web client, so there's no password, no MFA prompt and no stored profile.

- **Token:** `az account get-access-token --resource <environment URL> --query accessToken -o tsv`, for a user with access to F&O. On a dev environment the az CLI's delegated token is enough; no app registration. Pass it through an environment variable; never print it, log it or put it on a command line.
- **URL:** the environment URL exactly as it's registered for sign-in. Another host name for the same VM fails sign-in (AADSTS50011).
- **Certificate:** `ignoreHTTPSErrors: true` **only** while the environment's SSL certificate is expired (a dev VM's can be). LCS renews it under environment > Maintain > Rotate secrets > SSL; remove the option after that.
- **Setup:** Node 20 or later, `playwright` in a small tools folder (`npm ci` once), and `npx playwright install chromium` if Chromium isn't cached.

```js
import { chromium } from 'playwright';
const fno = process.env.FNO_URL, token = process.env.FNO_TOKEN;
const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({
  viewport: { width: 1600, height: 900 },
  // ignoreHTTPSErrors: true,   // only while the certificate is expired
});
// The token goes to the environment's origin only, never to a CDN or telemetry host.
const origin = new URL(fno).origin;
await context.route('**/*', (route) => new URL(route.request().url()).origin === origin
  ? route.continue({ headers: { ...route.request().headers(), authorization: `Bearer ${token}` } })
  : route.continue());
const page = await context.newPage();
await page.goto(`${fno}/?cmp=usmf&mi=<DisplayMenuItemName>`, { waitUntil: 'domcontentloaded', timeout: 180_000 });
await page.waitForSelector('[role="grid"]', { timeout: 180_000 });
const headers = await page.$$eval('[role="columnheader"]', (els) => els.map((e) => e.textContent?.trim()).filter(Boolean));
// grid cells are inputs: the first input of each row is the first column
const rows = await page.$$eval('[role="row"]', (rs) => rs.map((r) => r.querySelector('input')?.value).filter(Boolean));
await page.screenshot({ path: 'form.png' });
await browser.close();
```

The run on the 10.0.46 dev VM sent the header on every request (`extraHTTPHeaders`); this origin-only form hasn't been run yet. Routing turns off Playwright's HTTP cache for the context, so expect it to take longer than the measured 12–14 s. If the form doesn't load with it, check which origin the sign-in redirects to before widening the match.

**Playwright MCP** (`scripts/mcp-launch.mjs playwright`, extra flags in `FNO_PLAYWRIGHT_ARGS`): not run against F&O yet. Without a bearer header it needs a person to sign in once with MFA in a headed browser, kept with `--user-data-dir`; never type or store their password. `.claude/fno-vm.json` (written by `fno-vm-setup`) records the URL and default company, no secrets.

## A check

1. **Build, sync and recycle the AOS first** (`xpp-build`). The browser runs whatever the AOS has loaded.
2. **Open the form through its menu item** (company in `cmp`): `<environment URL>/?cmp=usmf&mi=<DisplayMenuItemName>`. F&O sends `mi=` to the form the menu item opens.
3. **Wait for the grid** (`[role="grid"]`), not a fixed delay: the shell loads, then the form. Read the accessibility tree rather than pixels: `[role="columnheader"]` for headers, `[role="row"]` for rows (each cell is an input), field labels and values, buttons by name.
4. **Check what the change promised.** For example:
   - the new field appears in the grid or field group with its label (not a label ID such as `@TAGLabels:Foo`, which means labels weren't compiled);
   - an enum shows its label: a value named `Work_x0020_Order` displays as "Work order";
   - a RecId field shows a code with a lookup, not a number;
   - a button opens the right form for the selected record.
5. **Read the message bar and infolog** after each action; errors appear there, not as exceptions.
6. **Leave the data as you found it,** or use a test company. Don't post or delete in shared demo data unless the user asked. Rows written through OData show in the form, which makes a quick end-to-end check.

## Evidence

The URL opened (menu item and company), what you checked, and what you saw: headers and row values, the error text if any. Keep the screenshot for a person; the text is the evidence. For a repeatable check, keep the script (menu item, actions, expected values) in the repo, so the next run follows the same path.
