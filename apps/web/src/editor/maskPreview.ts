export function maskToClipPath(maskId: string): string | undefined {
  switch (maskId) {
    case "circle":
      return "circle(42% at 50% 50%)";
    case "rectangle":
      return "inset(8% 12%)";
    case "cinematic":
      return "inset(12% 0)";
    case "heart":
      return "circle(38% at 50% 45%)";
    default:
      return undefined;
  }
}
