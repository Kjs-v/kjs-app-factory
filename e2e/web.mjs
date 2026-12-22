// Opens every HR screen at three sizes and does the main jobs. Needs the API, worker, web and fresh demo data.
import { chromium } from "playwright-core";
import { mkdirSync } from "node:fs";

const BASE = process.env.WEB ?? "http://localhost:3000";
const OUT = process.env.OUT ?? "shots";
mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({ channel: "chrome" });
let bad = 0;
const check = (ok, name, extra = "") => { if (!ok) bad++; console.log(ok ? "ok  " : "FAIL", name, extra); };

async function signIn(id, size = { width: 1280, height: 860 }) {
  const context = await browser.newContext({ viewport: size, geolocation: { latitude: 26.8, longitude: 80.9 }, permissions: ["geolocation"], timezoneId: "America/New_York" });
  const page = await context.newPage();
  page.on("console", (m) => { if (m.type() === "error" && !/tile\.openstreetmap|ERR_|status of (401|404|409|422)/.test(m.text())) check(false, `console on ${page.url()}`, m.text().slice(0, 300)); });
  page.on("pageerror", (e) => check(false, "script error", e.message.slice(0, 300)));
  await page.goto(`${BASE}/`);
  await page.waitForURL("**/login");
  await page.getByLabel("Employee ID").fill(id);
  await page.getByRole("button", { name: "Send code" }).click();
  await page.getByLabel("Code").fill("000000");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(`${BASE}/`);
  return page;
}

const PAGES = ["/", "/approvals", "/employees", "/employees/new", "/employees/import", "/leave", "/leave?tab=types", "/approvals?tab=leave", "/sites", "/sites/new", "/shifts", "/reports", "/months", "/roles", "/settings", "/hints", "/audit"];
async function tour(name, size) {
  const page = await signIn("ADMIN1", size);
  for (const path of PAGES) {
    await page.goto(BASE + path);
    await page.getByRole("heading", { level: 1 }).waitFor();
    await page.waitForLoadState("networkidle").catch(() => {});
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    const stuck = await page.getByText("Loading", { exact: true }).count();
    check(wide <= 0 && stuck === 0, `${name} ${path}`, wide > 0 ? `${wide}px too wide` : stuck ? "still loading" : "");
    await page.screenshot({ path: `${OUT}/${name}${path.replaceAll(/[/?=]/g, "_")}.png`, fullPage: false });
  }
  await page.context().close();
}

async function jobs() {
  const page = await signIn("ADMIN1");
  // A new site, set by the map field
  await page.goto(`${BASE}/sites/new`);
  const code = `T${Date.now() % 100000}`;
  await page.getByLabel("Site name").fill(`Test site ${code}`);
  await page.getByLabel("Short code").fill(code);
  await page.getByLabel("Latitude, longitude").fill("26.9, 80.95");
  await page.getByLabel("Exact radius").fill("250");
  await page.getByLabel("Ask for a second selfie").check();
  await page.getByRole("button", { name: "Add site" }).click();
  await page.waitForURL("**/sites");
  await page.getByRole("link", { name: `Test site ${code}` }).click();
  await page.getByLabel("Exact radius").waitFor();
  check((await page.getByLabel("Exact radius").inputValue()) === "250", "site saved with its radius");
  check(await page.getByLabel("Ask for a second selfie").isChecked(), "and with the head-turn check");
  await page.locator(".leaflet-interactive, .leaflet-overlay-pane path").first().waitFor({ state: "attached" });
  const before = await page.getByLabel("Latitude, longitude").inputValue();
  await page.getByRole("application").click({ position: { x: 90, y: 90 } });
  check((await page.getByLabel("Latitude, longitude").inputValue()) !== before, "a click on the map moves the circle");

  // A new employee, an activation code, a punch by the supervisor, then edit
  await page.goto(`${BASE}/employees/new`);
  const id = `N${Date.now() % 1000000}`;
  await page.getByLabel("Employee ID").fill(id);
  await page.getByLabel("Full name").fill("Zoya <b>Test</b>");
  await page.getByLabel("Joining date").fill("2026-12-01");
  await page.getByLabel("Site").selectOption({ label: "Plant One" });
  await page.getByLabel("Shift").selectOption({ index: 1 });
  await page.getByLabel("Supervisor").fill("Ramesh");
  await page.getByRole("button", { name: /Ramesh/ }).click();
  await page.getByRole("button", { name: "Add employee" }).click();
  await page.getByRole("heading", { name: "Zoya <b>Test</b>" }).waitFor();
  check(true, "employee added, typed HTML is shown as text");
  await page.getByRole("button", { name: "Activation code" }).click();
  await page.getByRole("button", { name: "Create the code" }).click();
  await page.getByText(/^[A-Z2-9]{10}$/).waitFor();
  check(true, "activation code");
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Punch for this person" }).click();
  await page.getByLabel("Reason").fill("Phone broken");
  await page.getByRole("button", { name: "Punch in now" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached" });
  await page.getByRole("button", { name: "Punches", exact: true }).first().click();
  await page.getByText("Phone broken").waitFor();
  check(true, "supervisor punch is on the day");
  await page.keyboard.press("Escape");

  // Roles for one person
  await page.getByRole("button", { name: "Roles" }).click();
  await page.getByRole("button", { name: "Add a role" }).click();
  await page.getByLabel("Role", { exact: true }).selectOption({ label: "Supervisor" });
  await page.getByRole("button", { name: "Save roles" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached" });
  check(true, "role given");

  // Leave: give days, stand in for the supervisor, last step, then see who is away
  await page.getByRole("button", { name: "Give or take days" }).click();
  await page.getByLabel("Days", { exact: true }).fill("4.5");
  await page.getByLabel("Reason").fill("Opening days");
  await page.getByRole("button", { name: "Save days" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached" });
  await page.getByText("4.5 left").waitFor();
  check(true, "leave days given");
  const asked = await askLeave("E1005");
  await page.goto(`${BASE}/approvals?tab=leave`);
  await page.getByRole("heading", { name: "Waiting for the supervisor" }).waitFor();
  const card = page.getByRole("article").filter({ hasText: "E1005" }).filter({ hasText: asked.reason });
  await card.getByRole("button", { name: "Approve" }).click();
  await page.getByLabel(/instead of the supervisor/).fill("Supervisor is away");
  await page.getByRole("dialog").getByRole("button", { name: "Approve" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached" });
  await card.getByText(/Supervisor: approved/).waitFor();
  await card.getByRole("button", { name: "Approve" }).click();
  await card.waitFor({ state: "detached" });
  await page.goto(`${BASE}/leave?month=${asked.day.slice(0, 7)}`);
  await page.getByText("E1005").first().waitFor();
  check(true, "leave approved in two steps");
  await page.getByRole("button", { name: "Leave types" }).click();
  await page.getByRole("button", { name: "Add a leave type" }).click();
  await page.getByLabel("Name").fill(`Festival ${id}`);
  await page.getByLabel("Short code").fill(id.slice(0, 8));
  await page.getByLabel("Give days by itself").selectOption("year");
  await page.getByLabel("Days each year").fill("2");
  await page.getByRole("button", { name: "Save leave type" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached" });
  await page.getByText("2 days every year").first().waitFor();
  check(true, "leave type added");
  await page.goBack().catch(() => {});
  await page.goto(`${BASE}/employees?q=${id}`);
  await page.getByRole("link", { name: "Zoya" }).click();

  // Leaving, and taking a wrong date back
  await page.getByRole("button", { name: "This person is leaving" }).click();
  await page.getByRole("button", { name: "Save the last day" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached" });
  await page.getByRole("button", { name: "Change the last day" }).click();
  await page.getByRole("button", { name: /is not leaving/ }).click();
  await page.getByRole("dialog").waitFor({ state: "detached" });
  await page.getByRole("button", { name: "This person is leaving" }).waitFor();
  check(true, "a wrong leaving date is taken back");

  // Import, a report, a setting
  await page.goto(`${BASE}/employees/import`);
  await page.getByLabel("CSV file").setInputFiles({ name: "a.csv", mimeType: "text/csv", buffer: Buffer.from(`employee_code,name,joined_on,site_code,shift\n${id}X,Imported Person,2026-12-01,HO,General\nBAD,No Site,2026-12-01,NOPE,General\n`) });
  await page.getByText("no active site with the code NOPE").waitFor();
  await page.getByRole("button", { name: /Save 1 people/ }).click();
  await page.getByText("Saved: 1 new").waitFor();
  check(true, "import with a preview");
  await page.goto(`${BASE}/reports`);
  await page.getByRole("button", { name: "Make the report" }).click();
  const [file] = await Promise.all([page.waitForEvent("download", { timeout: 40000 }), page.getByRole("link", { name: "Download" }).first().click({ timeout: 40000 })]);
  check(file.suggestedFilename().endsWith(".xlsx"), "report downloaded", file.suggestedFilename());
  await page.goto(`${BASE}/settings`);
  await page.getByRole("button", { name: "Change Company name" }).click();
  await page.getByLabel("Value").fill("KJS People");
  await page.getByRole("button", { name: "Save" }).click();
  await page.getByRole("dialog").waitFor({ state: "detached" });
  check(true, "setting changed");

  // Search in the address, and cookies the page can't read
  await page.goto(`${BASE}/employees`);
  await page.getByLabel("Search").fill(id);
  await page.waitForURL(`**q=${id}`);
  await page.getByRole("link", { name: "Zoya" }).waitFor();
  check((await page.evaluate(() => document.cookie)) === "", "tokens are hidden from the page");
  const other = await page.request.post(`${BASE}/api/v1/notifications/read`, { headers: { Origin: "https://evil.example" } });
  check(other.status() === 403, "another website can't act for you");
  // After a pause the short token is gone. Signing out must still end the session on the server
  const old = (await page.context().cookies()).find((c) => c.name === "kjs_refresh").value;
  await page.context().clearCookies({ name: "kjs_access" });
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.waitForURL("**/login");
  const reuse = await fetch(`${process.env.API ?? "http://localhost:8000"}/v1/auth/refresh`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: old }) });
  check(reuse.status === 401, "after signing out, an old copy of the session is useless");
  await page.goto(`${BASE}/employees`);
  await page.waitForURL("**/login");
  check(true, "signed out");
  await page.context().close();
}

async function askLeave(code) {
  const api = async (path, body, token) => {
    const r = await fetch(`${process.env.API ?? "http://localhost:8000"}/v1${path}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) }, body: body && JSON.stringify(body) });
    return { ok: r.ok, data: await r.json() };
  };
  const token = (await api("/auth/verify", { employee_code: code, code: "000000" })).data.access_token;
  const type = (await api("/leave/types", null, token)).data.find((t) => t.code === "LWP");
  for (let i = 0; i < 20; i++) { // a free working day; earlier runs may have taken some
    const day = new Date(Date.now() + (10 + Math.floor(Math.random() * 330)) * 86400_000).toISOString().slice(0, 10);
    const reason = `Trip ${Date.now()}`;
    if ((await api("/leave/requests", { type_id: type.id, start_day: day, end_day: day, reason }, token)).ok) return { day, reason };
  }
  throw new Error("no free day for leave");
}

async function limits() {
  const boss = await signIn("SUP1");
  await boss.getByRole("navigation").getByRole("link", { name: "Employees" }).waitFor();
  const links = await boss.getByRole("navigation").getByRole("link").allInnerTexts();
  check(links.length === 4 && !links.join().includes("Roles"), "a supervisor has a short menu", links.join(", "));
  await boss.goto(`${BASE}/roles`);
  await boss.getByText("You don't have permission").waitFor();
  check(true, "a supervisor can't open Roles");
  await boss.context().close();
  const worker = await signIn("E1001");
  await worker.getByText("This website is for HR and supervisors").waitFor();
  check(true, "an employee is told to use the phone");
  await worker.context().close();
}

try {
  await Promise.all([tour("desktop", { width: 1280, height: 860 }), jobs().then(limits)]);
  await Promise.all([tour("tablet", { width: 768, height: 1024 }), tour("phone", { width: 360, height: 740 })]);
} catch (e) {
  check(false, "stopped", String(e).slice(0, 900));
}
await browser.close();
console.log(bad ? `${bad} problems` : "all good");
process.exit(bad ? 1 : 0);
