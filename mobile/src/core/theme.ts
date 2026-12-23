// All colours and sizes. Change them here and the whole app changes.
export const color = {
  ground: "#F1F5F4", surface: "#FFFFFF", ink: "#12231F", soft: "#4F615B", line: "#D5DFDB",
  brand: "#0B6B57", brandDeep: "#084F40", brandTint: "#DFF0EA", onBrand: "#FFFFFF",
  good: "#17734F", goodTint: "#DCF3E7", wait: "#7D5100", waitTint: "#FDF0D1", waitFill: "#E9A820",
  stop: "#B3341F", stopTint: "#FBE3DE", calm: "#3D5A80", calmTint: "#E3EBF5",
} as const;
export const space = { xs: 4, s: 8, m: 16, l: 24, xl: 32 } as const;
export const text = { small: 14, body: 16, large: 19, title: 26, huge: 40 } as const;
export const radius = 14;
export const touch = 52;
export type Tone = "good" | "wait" | "stop" | "calm" | "plain";
export const tones: Record<Tone, { bg: string; fg: string }> = {
  good: { bg: color.goodTint, fg: color.good }, wait: { bg: color.waitTint, fg: color.wait }, stop: { bg: color.stopTint, fg: color.stop },
  calm: { bg: color.calmTint, fg: color.calm }, plain: { bg: color.ground, fg: color.soft },
};
