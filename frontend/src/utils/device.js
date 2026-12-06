const ua = typeof navigator !== "undefined" ? navigator.userAgent || "" : "";

export const isAndroid = () => /Android/i.test(ua);
export const isIOS = () =>
    /iPhone|iPad|iPod/i.test(ua) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

// Browsers built into apps (WhatsApp, Instagram, Facebook, ...) often block
// the camera and location, so students should open the link in Chrome/Safari.
export const getInAppBrowserName = () => {
    if (/WhatsApp/i.test(ua)) return "WhatsApp";
    if (/Instagram/i.test(ua)) return "Instagram";
    if (/FBAN|FBAV|FB_IAB/i.test(ua)) return "Facebook";
    if (/Snapchat/i.test(ua)) return "Snapchat";
    if (/Telegram/i.test(ua)) return "Telegram";
    if (/\bLine\//i.test(ua)) return "LINE";
    // Generic Android WebView marker
    if (isAndroid() && /; wv\)/i.test(ua)) return "this app";
    return null;
};

// GPS readings worse than this mean "Precise location" is almost certainly off.
export const APPROXIMATE_LOCATION_METERS = 1000;
