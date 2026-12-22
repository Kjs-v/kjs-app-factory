import { CameraView, useCameraPermissions } from "expo-camera";
import { ImageManipulator, SaveFormat } from "expo-image-manipulator";
import { useRef, useState } from "react";
import { Linking, StyleSheet, useWindowDimensions, View } from "react-native";
import { color, space } from "@/core/theme";
import { Banner, Button, T } from "@/core/ui";
import { useWords } from "@/core/words";

/** The front camera with an oval for the face. Gives back a small upright photo. Only the camera, never the gallery. */
export function Selfie({ onPhoto, note }: { onPhoto: (uri: string) => void; note?: string }) {
  const { t } = useWords();
  const camera = useRef<CameraView>(null);
  const [permission, ask] = useCameraPermissions();
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const { width, height } = useWindowDimensions();
  const frame = Math.min(width - space.m * 2, 420, height * 0.5);

  async function take() {
    setBusy(true);
    setFailed(false);
    try {
      const shot = await camera.current?.takePictureAsync({ quality: 0.8, exif: false, shutterSound: false });
      if (!shot) throw new Error("no photo");
      // The long side 720 is enough to match a face, and about 100 KB on a slow network
      const context = ImageManipulator.manipulate(shot.uri).resize(shot.height >= shot.width ? { height: 720 } : { width: 720 });
      const small = await (await context.renderAsync()).saveAsync({ compress: 0.75, format: SaveFormat.JPEG });
      onPhoto(small.uri);
    } catch {
      setFailed(true);
      setBusy(false);
    }
  }
  if (!permission) return null;
  if (!permission.granted)
    return (
      <View style={{ gap: space.m }}>
        <Banner tone="wait" icon="camera" title={t("camera_needed")} />
        <Button look="main" label={permission.canAskAgain ? t("allow_camera") : t("open_settings")} onPress={() => void (permission.canAskAgain ? ask() : Linking.openSettings())} />
      </View>
    );
  return (
    <View style={{ gap: space.m, alignItems: "center" }}>
      <T size="large" bold center>{note ?? t("look")}</T>
      <View style={[s.frame, { width: frame, height: frame * 1.15 }]}>
        <CameraView ref={camera} style={StyleSheet.absoluteFill} facing="front" mute onCameraReady={() => setReady(true)} onMountError={() => setFailed(true)} />
        <View pointerEvents="none" style={[s.oval, { width: frame * 0.62, height: frame * 0.84, borderRadius: frame }]} />
      </View>
      {failed && <Banner tone="stop" icon="alert-circle" title={t("camera_failed")} />}
      <Button look="main" icon="camera" label={t("take")} busy={busy} disabled={!ready} onPress={() => void take()} style={{ alignSelf: "stretch" }} />
    </View>
  );
}
const s = StyleSheet.create({
  frame: { borderRadius: 24, overflow: "hidden", backgroundColor: color.ink, alignItems: "center", justifyContent: "center" },
  oval: { borderWidth: 3, borderColor: "rgba(255,255,255,0.85)" },
});
