// Browser preview only. The HR website uses safe cookies instead.
export const secret = {
  get: async (k: string) => sessionStorage.getItem(k),
  set: async (k: string, v: string) => sessionStorage.setItem(k, v),
  remove: async (k: string) => sessionStorage.removeItem(k),
};
