import { Directory, File, Paths } from "expo-file-system";

/** Copies a photo from the cache, which the phone may empty, to the app's own storage. */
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
/** Pictures of the camera that nobody needs any more. */
export function dropCache(...uris: (string | null | undefined)[]) {
  for (const uri of uris)
    try {
      if (uri) new File(uri).delete();
    } catch {
      // Already gone: fine
    }
}
/** Photos without a waiting punch, for example after a full phone. Young ones may belong to a punch that is being saved. */
export function sweep(known: Set<string>) {
  const folder = new Directory(Paths.document, "punches");
  if (!folder.exists) return;
  for (const f of folder.list())
    if (f instanceof File && !known.has(f.name) && (f.modificationTime ?? Date.now()) < Date.now() - 86400_000) dropPhoto(f.name);
}
export async function attach(form: FormData, field: string, name: string): Promise<boolean> {
  const f = find(name);
  if (!f.exists) return false;
  form.append(field, f as unknown as Blob, "selfie.jpg");
  return true;
}
export const attachCache = async (form: FormData, field: string, uri: string) => form.append(field, new File(uri) as unknown as Blob, "photo.jpg");
