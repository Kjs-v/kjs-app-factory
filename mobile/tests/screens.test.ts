const { readdirSync, readFileSync } = jest.requireActual<{ readdirSync: (p: string) => string[]; readFileSync: (p: string, e: string) => string }>("fs");

// A screen that is not listed in the layout opens for everybody, also before signing in
test("every screen is behind the right door", () => {
  const layout = readFileSync("app/_layout.tsx", "utf8");
  const screens = readdirSync("app").filter((f) => !f.startsWith("_")).flatMap((f) => (f === "day" ? ["day/[date]"] : [f.replace(".tsx", "")]));
  expect(screens.filter((s) => !layout.includes(`name="${s}"`))).toEqual([]);
});
