import * as SecureStore from "expo-secure-store";

// Readable after the first unlock, so waiting punches can be sent. Never copied to a new phone through a backup.
const options = { keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY };
export const secret = {
  get: (k: string) => SecureStore.getItemAsync(k, options),
  set: (k: string, v: string) => SecureStore.setItemAsync(k, v, options),
  remove: (k: string) => SecureStore.deleteItemAsync(k, options),
};
