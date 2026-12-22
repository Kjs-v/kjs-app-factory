import { Directory, File, Paths } from "expo-file-system";

/** Moves a photo from the cache, which the phone may empty, to the app's own storage. */
export async function keepPhoto(uri: string, id: string): Promise<string> {
  const folder = new Directory(Paths.document, "punches");
  if (!folder.exists) folder.create({ intermediates: true });
  const target = new File(folder, `${id}.jpg`);
  await new File(uri).copy(target);
  if (!target.exists || !target.size) throw new Error("photo not saved");
  return `${id}.jpg`; // only the name: iOS changes the folder's full path with every app update
}
const find = (name: string) => new File(Paths.document, "punches", name);

export function dropPhoto(name: string) {
  try {
    const f = find(name);
    if (f.exists) f.delete();
  } catch {
    // Already gone: fine
  }
}
export async function attach(form: FormData, field: string, name: string): Promise<boolean> {
  const f = find(name);
  if (!f.exists) return false;
  form.append(field, f as unknown as Blob, "selfie.jpg");
  return true;
}
export const attachCache = async (form: FormData, field: string, uri: string) => form.append(field, new File(uri) as unknown as Blob, "photo.jpg");
