import { useState } from "react";
import { isAndroid, isIOS, getInAppBrowserName } from "../utils/device";
import { FiAlertTriangle, FiCopy, FiExternalLink, FiRefreshCw, FiX } from "react-icons/fi";

// ---------- Step-by-step instructions ----------

const HELP = {
    location_denied: {
        title: "Allow location access",
        why: "Attendance needs your location to check that you are in the classroom.",
        android: [
            "Tap the lock (🔒) or ⓘ icon at the left of the web address bar.",
            "Tap Permissions → Location → Allow.",
            "Come back and tap “I turned it on”.",
        ],
        ios: [
            "Open the Settings app.",
            "Go to Privacy & Security → Location Services and turn it ON.",
            "Scroll down to Safari Websites → choose “While Using the App”.",
            "Come back to this page and tap “I turned it on”.",
        ],
    },
    location_off: {
        title: "Turn on Location (GPS)",
        why: "Your phone's location is switched off, so we cannot find where you are.",
        android: [
            "Swipe down from the top of the screen.",
            "Tap the Location (📍) button to turn it ON.",
            "Come back and tap “I turned it on”.",
        ],
        ios: [
            "Open the Settings app.",
            "Go to Privacy & Security → Location Services and turn it ON.",
            "Come back to this page and tap “I turned it on”.",
        ],
    },
    precise_off: {
        title: "Turn on Precise Location",
        why: "Your phone is only sharing an approximate location (a few km), which is not enough to check you are in the classroom.",
        android: [
            "Open the Settings app → Location → App location permissions.",
            "Tap Chrome.",
            "Turn ON “Use precise location”.",
            "Also in Settings → Location → Location services, turn ON “Google Location Accuracy”.",
            "Come back and tap “I turned it on”.",
        ],
        ios: [
            "Open the Settings app → Privacy & Security → Location Services.",
            "Tap Safari Websites.",
            "Turn ON “Precise Location”.",
            "Come back to this page and tap “I turned it on”.",
        ],
    },
    camera_denied: {
        title: "Allow camera access",
        why: "The camera is needed to verify your face.",
        android: [
            "Tap the lock (🔒) or ⓘ icon at the left of the web address bar.",
            "Tap Permissions → Camera → Allow.",
            "If it is still blocked: Settings → Apps → Chrome → Permissions → Camera → Allow.",
            "Come back and tap “I turned it on”.",
        ],
        ios: [
            "Open the Settings app → Safari (on newer iPhones: Apps → Safari).",
            "Tap Camera → choose Allow.",
            "Come back to this page and tap “I turned it on”.",
        ],
    },
};

// ---------- Settings help popup ----------

export function SettingsHelpModal({ type, onRetry, onClose }) {
    const help = HELP[type];
    if (!help) return null;

    const platform = isIOS() ? "ios" : "android";
    const steps = help[platform];

    return (
        <div className="fixed inset-0 z-[1000] flex items-end sm:items-center justify-center bg-black/60 px-3 pb-3 sm:pb-0">
            <div className="bg-white w-full max-w-md rounded-3xl shadow-2xl p-6 relative max-h-[90vh] overflow-y-auto">
                {onClose && (
                    <button
                        onClick={onClose}
                        className="absolute top-4 right-4 text-gray-400 hover:text-gray-700"
                        aria-label="Close"
                    >
                        <FiX className="w-6 h-6" />
                    </button>
                )}

                <div className="flex items-center gap-3 mb-3">
                    <div className="w-12 h-12 rounded-full bg-orange-100 flex items-center justify-center flex-shrink-0">
                        <FiAlertTriangle className="w-6 h-6 text-orange-600" />
                    </div>
                    <h2 className="text-xl font-bold text-gray-900 pr-6">{help.title}</h2>
                </div>

                <p className="text-gray-600 mb-4">{help.why}</p>

                <p className="text-sm font-semibold text-gray-500 mb-2">
                    {platform === "ios" ? "On iPhone:" : "On Android:"}
                </p>
                <ol className="space-y-3 mb-6">
                    {steps.map((step, i) => (
                        <li key={i} className="flex gap-3">
                            <span className="w-7 h-7 rounded-full bg-blue-600 text-white text-sm font-bold flex items-center justify-center flex-shrink-0">
                                {i + 1}
                            </span>
                            <span className="text-gray-800 pt-0.5">{step}</span>
                        </li>
                    ))}
                </ol>

                <button
                    onClick={onRetry}
                    className="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-3 rounded-xl flex items-center justify-center gap-2"
                >
                    <FiRefreshCw className="w-5 h-5" /> I turned it on
                </button>
            </div>
        </div>
    );
}

// ---------- "Open in Chrome / Safari" gate for in-app browsers ----------

export function InAppBrowserGate({ children }) {
    const appName = getInAppBrowserName();
    const [dismissed, setDismissed] = useState(false);
    const [copied, setCopied] = useState(false);

    if (!appName || dismissed) return children;

    const url = window.location.href;

    const openInChrome = () => {
        const { host, pathname, search, hash } = window.location;
        window.location.href =
            `intent://${host}${pathname}${search}${hash}` +
            `#Intent;scheme=https;package=com.android.chrome;` +
            `S.browser_fallback_url=${encodeURIComponent(url)};end`;
    };

    const copyLink = async () => {
        try {
            await navigator.clipboard.writeText(url);
        } catch {
            const input = document.createElement("input");
            input.value = url;
            document.body.appendChild(input);
            input.select();
            document.execCommand("copy");
            document.body.removeChild(input);
        }
        setCopied(true);
    };

    return (
        <div className="min-h-screen flex items-center justify-center bg-slate-100 px-4">
            <div className="bg-white w-full max-w-md rounded-3xl shadow-2xl p-6 text-center">
                <div className="w-16 h-16 rounded-full bg-orange-100 flex items-center justify-center mx-auto mb-4">
                    <FiExternalLink className="w-8 h-8 text-orange-600" />
                </div>
                <h1 className="text-2xl font-bold text-gray-900 mb-2">
                    Open in {isIOS() ? "Safari" : "Chrome"}
                </h1>
                <p className="text-gray-600 mb-6">
                    You opened this link inside {appName}. {appName === "this app" ? "It" : appName} blocks
                    the camera and location needed for attendance.
                </p>

                {isAndroid() ? (
                    <button
                        onClick={openInChrome}
                        className="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-3 rounded-xl flex items-center justify-center gap-2 mb-3"
                    >
                        <FiExternalLink className="w-5 h-5" /> Open in Chrome
                    </button>
                ) : (
                    <ol className="text-left space-y-3 mb-5">
                        <li className="flex gap-3">
                            <span className="w-7 h-7 rounded-full bg-blue-600 text-white text-sm font-bold flex items-center justify-center flex-shrink-0">1</span>
                            <span className="text-gray-800 pt-0.5">Tap the <b>Share</b> or <b>⋯</b> button on this screen.</span>
                        </li>
                        <li className="flex gap-3">
                            <span className="w-7 h-7 rounded-full bg-blue-600 text-white text-sm font-bold flex items-center justify-center flex-shrink-0">2</span>
                            <span className="text-gray-800 pt-0.5">Choose <b>Open in Safari</b> (or Open in Browser).</span>
                        </li>
                        <li className="flex gap-3">
                            <span className="w-7 h-7 rounded-full bg-blue-600 text-white text-sm font-bold flex items-center justify-center flex-shrink-0">3</span>
                            <span className="text-gray-800 pt-0.5">If you don't see it, copy the link below and paste it in Safari.</span>
                        </li>
                    </ol>
                )}

                <button
                    onClick={copyLink}
                    className="w-full border-2 border-blue-600 text-blue-700 font-bold py-3 rounded-xl flex items-center justify-center gap-2 mb-4"
                >
                    <FiCopy className="w-5 h-5" /> {copied ? "Link copied!" : "Copy link"}
                </button>

                <button
                    onClick={() => setDismissed(true)}
                    className="text-sm text-gray-500 underline"
                >
                    Continue here anyway
                </button>
            </div>
        </div>
    );
}
