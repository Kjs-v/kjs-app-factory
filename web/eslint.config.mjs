import next from "eslint-config-next/core-web-vitals";
import ts from "eslint-config-next/typescript";

const config = [...next, ...ts, // After signing in or out the whole page is loaded again on purpose: nothing of the last person stays in memory
  { rules: { "@next/next/no-location-assign-relative-destination": "off" } }, { ignores: [".next/**", "next-env.d.ts"] }];
export default config;
