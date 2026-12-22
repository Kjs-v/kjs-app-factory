// A worker and a supervisor use the phone app: face photo, punches, wrong place, wrong face, no network, corrections.
// The camera shows test photos and the place is made up, but the server and the face check are the real ones.
import { chromium } from "playwright-core";
import { createServer } from "node:http";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { extname, join } from "node:path";

const API = process.env.API ?? "http://localhost:8000";
const APP = "http://localhost:8081";
const OUT = process.env.OUT ?? "shots";
const DIST = "../mobile/dist/web";
const PHOTOS = "../backend/tests/photos";
mkdirSync(OUT, { recursive: true });
const TYPES = { ".js": "text/javascript", ".html": "text/html", ".ttf": "font/ttf", ".png": "image/png", ".json": "application/json" };
const server = createServer((q, r) => {
  let f = join(DIST, decodeURIComponent(new URL(q.url, APP).pathname));
  if (!existsSync(f) || !extname(f)) f = join(DIST, "index.html");
  r.writeHead(200, { "Content-Type": TYPES[extname(f)] ?? "application/octet-stream" }).end(readFileSync(f));
}).listen(8081);

let bad = 0;
const check = (ok, name, extra = "") => { if (!ok) bad++; console.log(ok ? "ok  " : "FAIL", name, extra); };

async function api(path, body, token) {
  const r = await fetch(`${API}/v1${path}`, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) }, body: body ? JSON.stringify(body) : undefined });
  if (!r.ok) throw new Error(`${path} ${r.status} ${await r.text()}`);
  return r.status === 204 ? null : r.json();
}
/** Fresh people for every run, all at the head office under Ramesh (SUP1). */
async function people(n) {
  const { access_token: t } = await api("/auth/verify", { employee_code: "ADMIN1", code: "000000" });
  const site = (await api("/sites", null, t)).find((s) => s.code === "HO");
  const shift = (await api("/shifts", null, t)).find((s) => s.name === "General");
  const boss = (await api("/employees?search=SUP1", null, t)).items[0];
  const out = [];
  for (let i = 0; i < n; i++) {
    const code = `P${Date.now() % 10_000_000}${i}`;
    await api("/employees", { employee_code: code, name: `Farhan Test ${code}`, joined_on: "2026-12-01", site_id: site.id, shift_id: shift.id, supervisor_id: boss.id, department: "Quality", job_title: "Operator" }, t);
    out.push(code);
  }
  return { codes: out, site };
}

const browser = await chromium.launch({ channel: "chrome" });
const photo = (n) => `data:image/jpeg;base64,${readFileSync(`${PHOTOS}/${n}.jpg`).toString("base64")}`;
const faces = Object.fromEntries(["a1", "a2", "b1"].map((n) => [n, photo(n)]));

const SAY = {
  English: { id: "Employee ID", have: "I have a code from HR", code: "Code", sign: "Sign in", read: "I have read this", home: /^Punch (in|out)$/ },
  "हिन्दी": { id: "कर्मचारी आईडी", have: "मेरे पास HR का कोड है", code: "कोड", sign: "साइन इन", read: "मैंने पढ़ लिया", home: /^पंच (इन|आउट)$/, tabs: ["होम", "मेरे दिन", "और"] },
  "తెలుగు": { id: "ఉద్యోగి ఐడీ", have: "నా దగ్గర HR ఇచ్చిన కోడ్ ఉంది", code: "కోడ్", sign: "సైన్ ఇన్", read: "నేను ఇది చదివాను", home: /^పంచ్ (ఇన్|అవుట్)$/, tabs: ["హోమ్", "నా రోజులు", "మరిన్ని"] },
};
async function phone(id, { size = { width: 390, height: 844 }, place, language = "English", scale = 1 }) {
  const context = await browser.newContext({ viewport: size, permissions: ["geolocation", "camera"], geolocation: { latitude: place.lat, longitude: place.lng, accuracy: 12 }, hasTouch: true, isMobile: true, timezoneId: "America/New_York", locale: "en-IN" });
  await context.addInitScript(({ faces, scale }) => {
    const CLOSE = { a1: [131, 45, 166, 222], a2: [186, 46, 266, 355] };
    window.__face = "a1";
    const canvas = document.createElement("canvas");
    canvas.width = 720; canvas.height = 960;
    const pictures = Object.fromEntries(Object.entries(faces).map(([k, v]) => { const i = new Image(); i.src = v; return [k, i]; }));
    const draw = () => {
      const [name, close] = window.__face.split(" "), i = pictures[name], g = canvas.getContext("2d");
      g.fillStyle = "#777"; g.fillRect(0, 0, 720, 960);
      if (close) g.drawImage(i, ...CLOSE[name], 0, 0, 720, 960); // the face fills the oval, like a real selfie
      else if (i?.width) { const s = Math.max(720 / i.width, 960 / i.height); g.drawImage(i, (720 - i.width * s) / 2, (960 - i.height * s) / 2, i.width * s, i.height * s); }
    };
    setInterval(draw, 100);
    navigator.mediaDevices.getUserMedia = async () => { draw(); return canvas.captureStream(10); };
    if (scale !== 1) addEventListener("DOMContentLoaded", () => { document.documentElement.style.zoom = String(scale); });
  }, { faces, scale });
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  page.on("pageerror", (e) => check(false, "script error", e.message.slice(0, 300)));
  page.on("console", (m) => { if (m.type() === "error" && !/status of|ERR_/.test(m.text())) check(false, "console", m.text().slice(0, 300)); });
  await page.goto(APP);
  if (language !== "English") await page.getByRole("radio", { name: language }).click();
  const say = SAY[language];
  await page.getByLabel(say.id).fill(id);
  await page.getByRole("button", { name: say.have }).click();
  await page.getByLabel(say.code, { exact: true }).fill("000000");
  await page.getByRole("button", { name: say.sign }).click();
  const read = page.getByRole("button", { name: say.read });
  const home = page.getByRole("button", { name: say.home });
  await read.or(home).first().waitFor();
  if (await read.isVisible()) { await shot(page, "notice"); await read.click(); }
  await home.first().waitFor();
  return page;
}
const shot = (page, name) => page.screenshot({ path: `${OUT}/m_${name}.png` });
const face = (page, name) => page.evaluate((n) => { window.__face = n; }, name);
const press = (page, name) => page.getByRole("button", { name, exact: true }).last().click();
// Only the server is cut off. A real phone has all screens inside the app, a browser loads them one by one
const network = (page, on) => (on ? page.context().unroute(`${API}/**`) : page.context().route(`${API}/**`, (r) => r.abort()));
async function punch(page, kind) {
  await press(page, kind);
  await press(page, "Take the selfie");
}

/** A site that asks for a second selfie with the head turned. */
async function headTurn() {
  const { access_token: t } = await api("/auth/verify", { employee_code: "HR1", code: "000000" });
  const code = `H${Date.now() % 1_000_000}`;
  const shift = (await api("/shifts", null, t)).find((s) => s.name === "General");
  await api("/sites", { code, name: `Head turn ${code}`, lat: 26.7, lng: 80.9, radius_m: 100, head_turn: true }, t);
  const site = (await api("/sites", null, t)).find((s) => s.code === code);
  await api("/employees", { employee_code: `${code}E`, name: `Turning ${code}`, joined_on: "2026-12-01", site_id: site.id, shift_id: shift.id, supervisor_id: null, department: "Quality", job_title: "Operator" }, t);
  const page = await phone(`${code}E`, { place: site, size: { width: 320, height: 568 } });
  await page.goto(`${APP}/face`);
  await page.getByRole("checkbox").click();
  await press(page, "Take the photo");
  await page.waitForTimeout(700);
  await press(page, "Take the selfie");
  await page.getByText("Sent. Your supervisor will approve it.").waitFor();
  await page.goto(APP); // opened by its address, so there is no screen to go back to
  await face(page, "a1 close");
  await press(page, "Punch in");
  await press(page, "Take the selfie");
  await page.getByText("Now turn your head a little to one side").waitFor();
  await shot(page, "turn");
  await press(page, "Take the second photo");
  await page.getByText("Turn your head a little more in the second photo").waitFor();
  check(true, "the same picture twice is refused where the head must turn");
  await press(page, "Try again");
  await press(page, "Take the selfie");
  await page.getByText("Now turn your head a little to one side").waitFor();
  await face(page, "a2 close");
  await page.waitForTimeout(500);
  await press(page, "Take the second photo");
  await page.getByText(/Punched in at/).waitFor();
  check(true, "a turned head punches in");
  await page.context().close();
}

async function worker(code, site) {
  const page = await phone(code, { place: site });
  await page.getByText("Add your face photo").waitFor();
  await shot(page, "home_new");
  await press(page, "Punch in");
  await page.getByText("Add your face photo first, then punch").waitFor();
  check(true, "no punch before there is a face photo");
  await press(page, "Add your face photo");
  check(await page.getByRole("button", { name: "Take the photo" }).isDisabled(), "no photo without agreeing");
  await page.getByRole("checkbox").click();
  await shot(page, "face");
  await press(page, "Take the photo");
  await page.waitForTimeout(700);
  await press(page, "Take the selfie");
  await page.getByText("Sent. Your supervisor will approve it.").waitFor();
  check(true, "face photo sent");
  await press(page, "OK");
  await page.getByText("Your face photo waits for approval").first().waitFor();

  await page.context().setGeolocation({ latitude: site.lat + 0.02, longitude: site.lng, accuracy: 12 });
  await press(page, "Punch in");
  await page.getByText("You are outside your work site").waitFor();
  check(await page.getByText("You are 2.2 km from the middle of the site").isVisible(), "outside the circle is refused, with the distance");
  await shot(page, "outside");
  await page.context().setGeolocation({ latitude: site.lat, longitude: site.lng, accuracy: 900 });
  await press(page, "Try again");
  await page.getByText("The phone is not sure where you are").waitFor({ timeout: 20000 });
  check(true, "a weak GPS reading is refused");
  await page.context().setGeolocation({ latitude: site.lat + 0.0005, longitude: site.lng, accuracy: 12 });
  await press(page, "Try again");
  await face(page, "b1");
  await page.waitForTimeout(500);
  await shot(page, "camera");
  await press(page, "Take the selfie");
  await page.getByText("The selfie does not match your face photo").waitFor();
  check(true, "another person's face is refused");
  await shot(page, "wrong_face");
  await face(page, "a2");
  await press(page, "Try again");
  await page.waitForTimeout(500);
  await press(page, "Take the selfie");
  await page.getByText(/Punched in at \d\d:\d\d/).waitFor();
  check(true, "the right face at the right place punches in");
  await shot(page, "done");
  await press(page, "OK");
  await page.getByText(/In since/).first().waitFor();
  await page.waitForTimeout(400);
  await shot(page, "home_in");

  // No network: the punch is kept, survives a closed app, and goes later
  await network(page, false);
  await punch(page, "Punch out");
  await page.getByText(/Saved on this phone at/).waitFor();
  await shot(page, "offline");
  await press(page, "OK");
  await page.getByText("1 waiting to be sent").first().waitFor();
  check(await page.getByText(/Out at/).first().isVisible(), "a punch without network is kept and shown");
  await network(page, true);
  await page.reload();
  await page.evaluate(() => { window.__face = "a2"; });
  await page.getByText(/^in \d\d:\d\d, out/).waitFor();
  check((await page.getByText("1 waiting to be sent").count()) === 0, "it is sent by itself when the network is back");

  // Without network, outside the circle, and with a wrong face: kept, and the supervisor decides, also when it is sent at once
  await network(page, false);
  await page.context().setGeolocation({ latitude: site.lat + 0.02, longitude: site.lng, accuracy: 12 });
  await press(page, "Punch in");
  await face(page, "b1");
  await page.waitForTimeout(500);
  await press(page, "Take the selfie");
  await page.getByText(/Saved on this phone at/).waitFor();
  await network(page, true);
  await page.context().setGeolocation({ latitude: site.lat, longitude: site.lng, accuracy: 12 });
  await press(page, "OK");
  await press(page, "Send now");
  await page.getByText(/^in \d\d:\d\d, out \d\d:\d\d, in/).waitFor();
  check((await page.getByText(/was not accepted/).count()) === 0, "what the phone promised without network is kept: a supervisor decides");
  await face(page, "a2");

  await page.getByRole("tab", { name: "My days" }).click();
  await page.getByText("Being checked").first().waitFor();
  await shot(page, "days");
  await page.getByRole("button", { name: /^\w{3}, \d+ \w+/ }).last().click();
  await page.waitForURL("**/day/**");
  await press(page, "Ask for a correction");
  const was = await page.getByLabel("Time in", { exact: true }).inputValue();
  await page.getByLabel("Time in", { exact: true }).fill("25:99");
  await page.getByLabel("Reason").fill("Forgot to punch");
  await press(page, "Send");
  await page.getByText("Write the time like 09:00").waitFor();
  check(true, "an impossible time is refused");
  await shot(page, "correction");
  await page.getByLabel("Time in", { exact: true }).fill(was);
  await page.getByLabel("Time out", { exact: true }).fill("");
  await press(page, "Send");
  await page.getByText("Sent to your supervisor").waitFor();
  check(true, "correction asked");

  // Leave: kind, days on the calendar, reason
  await page.goto(`${APP}/leave`);
  await page.getByText("You have not asked for leave yet").waitFor();
  await press(page, "Ask for leave");
  await page.getByText("Choose the kind of leave first").waitFor();
  check(await page.getByRole("button", { name: "Send" }).last().isDisabled(), "leave can't be sent empty");
  await page.getByRole("radio", { name: /^Casual leave/ }).click();
  await press(page, "Later month");
  await page.getByRole("button", { name: LEAVE.first }).click();
  await page.getByRole("button", { name: LEAVE.last }).click();
  await page.getByText(/^\d+ working days/).waitFor();
  await page.getByText(/days more than you have/).waitFor();
  check(true, "too many days: a warning, not a stop");
  await page.getByLabel("Reason").fill("Family wedding");
  await shot(page, "leave_ask");
  await press(page, "Send");
  await page.getByText("Waits for the supervisor").waitFor();
  check(true, "leave asked");
  await shot(page, "leave");
  return page;
}

/** Two working days in the next month. */
const LEAVE = (() => {
  const now = new Date(Date.now() + 330 * 60_000);
  const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + 1, 11));
  while (d.getUTCDay() !== 2) d.setUTCDate(d.getUTCDate() + 1);
  const name = (x) => `${["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][x.getUTCDay()]}, ${x.getUTCDate()} ${x.toLocaleString("en-US", { month: "long", timeZone: "UTC" })}`;
  return { first: name(d), last: name(new Date(d.getTime() + 86400_000)) };
})();

async function supervisor(code, site) {
  const page = await phone("SUP1", { place: site });
  await page.getByRole("tab", { name: "Team" }).click();
  await page.getByText(/of \d+ are in/).waitFor();
  await page.getByLabel("Search by name or ID").fill(code);
  await page.getByText(`Farhan Test ${code}`).waitFor();
  await shot(page, "team");
  await page.getByRole("button", { name: /^Approvals/ }).click();
  const decide = async (tab) => {
    await press(page, tab);
    const name = page.getByText(`Farhan Test ${code}`, { exact: true }).last();
    await name.waitFor();
    const card = name.locator("xpath=..");
    if (tab === "Face photos") { await card.getByRole("button", { name: "Show the photo" }).click(); await card.getByRole("img").first().waitFor(); await shot(page, "approve_face"); }
    // Two punches may wait for the same person
    for (let left = await page.getByText(`Farhan Test ${code}`, { exact: true }).count() - 1; left > 0; left--) {
      await card.getByRole("button", { name: "Approve" }).click();
      await page.waitForFunction(([t, n]) => [...document.querySelectorAll("div")].filter((d) => d.childElementCount === 0 && d.textContent === t).length <= n, [`Farhan Test ${code}`, left]);
    }
    check(true, `supervisor approves: ${tab}`);
  };
  await decide("Punches");
  await decide("Face photos");
  await decide("Corrections");
  await decide("Leave");
  await page.context().close();
}

async function small(code, site, language, name) {
  // The smallest phones (iPhone SE 1, old Android) and very large text
  const page = await phone(code, { place: site, size: { width: 320, height: 568 }, language, scale: 1.25 });
  await page.waitForTimeout(500);
  const fits = async (screen) => {
    await page.waitForTimeout(500);
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    check(wide <= 1, `small phone, ${name}, large text: ${screen}`, wide > 1 ? `${wide}px too wide` : "");
    await shot(page, `small_${name}_${screen}`);
  };
  for (const [i, screen] of ["home", "days", "more"].entries()) {
    await page.getByRole("tab", { name: SAY[language].tabs[i] }).click();
    await fits(screen);
  }
  await page.goto(`${APP}/leave-ask`);
  await fits("leave");
  await page.context().close();
}

try {
  const { codes, site } = await people(3);
  const [page] = await Promise.all([worker(codes[0], site), small(codes[1], site, "हिन्दी", "Hindi"), small(codes[2], site, "తెలుగు", "Telugu")]);
  await supervisor(codes[0], site);
  await page.goto(APP);
  await page.getByRole("tab", { name: /More/ }).click();
  await page.getByRole("button", { name: /^Messages/ }).click();
  await page.getByText(/face photo (was|is) approved/i).last().waitFor();
  check(true, "the worker is told");
  await shot(page, "messages");
  await page.getByText(/Your supervisor agreed to your leave/).waitFor();

  // HR has the last word, and decides about the days above the balance
  const { access_token: hr } = await api("/auth/verify", { employee_code: "HR1", code: "000000" });
  const asked = (await api("/leave/requests/waiting", null, hr)).items.find((r) => r.employee_code === codes[0]);
  await api(`/leave/requests/${asked.id}/decision`, { approve: true, note: "", extra_as: "unpaid" }, hr);
  await page.goto(`${APP}/leave`);
  await page.getByText("Approved", { exact: true }).waitFor();
  await page.getByText("2 unpaid").waitFor();
  check(true, "leave approved by supervisor and HR");
  await press(page, "Take back");
  await press(page, "Take back");
  await page.getByText("Asked to take back").waitFor();
  check(true, "taking approved leave back is asked");
  await page.goto(`${APP}/more`);
  await page.getByText("Approved", { exact: true }).first().waitFor();
  await shot(page, "more");
  await press(page, "Sign out");
  await press(page, "Sign out");
  await page.getByLabel("Employee ID").waitFor();
  check(true, "signed out");
  await headTurn();
} catch (e) {
  check(false, "stopped", String(e).slice(0, 700));
  let i = 0;
  for (const c of browser.contexts()) for (const p of c.pages()) await p.screenshot({ path: `${OUT}/m_stop${i++}.png` }).catch(() => {});
}
await browser.close();
server.close();
console.log(bad ? `${bad} problems` : "all good");
process.exit(bad ? 1 : 0);
