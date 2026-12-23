// Browser preview: photos are kept as text, so they survive a reload like on a phone.
const key = (name: string) => `preview.photo.${name}`;
const blob = async (uri: string) => (await fetch(uri)).blob();
export async function keepPhoto(uri: string, id: string): Promise<string> {
  const data = await blob(uri);
  localStorage.setItem(key(id), await new Promise<string>((done) => {
    const r = new FileReader();
    r.onload = () => done(String(r.result));
    r.readAsDataURL(data);
  }));
  return id;
}
export const dropPhoto = (name: string) => localStorage.removeItem(key(name));
export const dropCache = (..._: (string | null | undefined)[]) => {};
export const sweep = (_: Set<string>) => {};
export async function attach(form: FormData, field: string, name: string): Promise<boolean> {
  const uri = localStorage.getItem(key(name));
  if (!uri) return false;
  form.append(field, await blob(uri), "selfie.jpg");
  return true;
}
export const attachCache = async (form: FormData, field: string, uri: string) => form.append(field, await blob(uri), "photo.jpg");
