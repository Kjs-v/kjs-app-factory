import type { ExpoConfig } from "expo/config";

// Before the first store build: choose the final name and ids. They can't be changed later.
const config: ExpoConfig = {
  name: "KJS People",
  slug: "kjs-people",
  version: "0.1.0",
  scheme: "kjspeople",
  orientation: "portrait",
  userInterfaceStyle: "light",
  icon: "./assets/icon.png",
  ios: {
    bundleIdentifier: "com.kjs.people",
    supportsTablet: true,
    infoPlist: { ITSAppUsesNonExemptEncryption: false },
  },
  android: {
    package: "com.kjs.people",
    adaptiveIcon: { foregroundImage: "./assets/icon-front.png", backgroundColor: "#0B6B57" },
    permissions: ["ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION", "CAMERA"],
    // The library adds these; we never use them
    blockedPermissions: [
      "android.permission.ACCESS_BACKGROUND_LOCATION",
      "android.permission.FOREGROUND_SERVICE",
      "android.permission.FOREGROUND_SERVICE_LOCATION",
      "android.permission.RECORD_AUDIO",
    ],
  },
  web: { output: "single" },
  plugins: [
    "expo-router",
    "expo-sqlite",
    "expo-secure-store",
    "expo-localization",
    ["expo-splash-screen", { image: "./assets/icon-front.png", backgroundColor: "#0B6B57", imageWidth: 180 }],
    [
      "expo-location",
      {
        locationWhenInUsePermission: "Your location is read only when you punch in or out, to check that you are at your work site.",
        locationAlwaysPermission: false,
        locationAlwaysAndWhenInUsePermission: false,
        isIosBackgroundLocationEnabled: false,
        isAndroidBackgroundLocationEnabled: false,
      },
    ],
    ["expo-camera", { cameraPermission: "The camera takes the selfie for your attendance.", microphonePermission: false, recordAudioAndroid: false }],
  ],
  experiments: { typedRoutes: true },
};
export default config;
