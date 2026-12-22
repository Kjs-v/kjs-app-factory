import { has, type useWords, type Word } from "@/core/words";

type Words = ReturnType<typeof useWords>;
type Message = { kind: string; title: string; data: Record<string, unknown> };

/** A message in the person's own language. The server's English text is used for kinds this app doesn't know. */
export function sentence(n: Message, w: Words): string {
  const v = (k: string) => (typeof n.data[k] === "string" ? n.data[k] : "");
  const base = `m_${n.kind.replace(".", "_")}`;
  const result = v("result");
  const key = result ? `${base}_${result}` : base;
  if (!has(key)) return n.title;
  const values = { name: v("name"), day: v("day") && w.day(v("day")), dates: v("start") && w.days(v("start"), v("end")), kind: v("punch") ? w.t(v("punch") === "out" ? "out" : "in") : "" };
  const text = w.t(key as Word, values);
  return n.data && Object.keys(n.data).length ? text : n.title;
}
