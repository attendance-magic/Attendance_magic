import { useEffect, useRef, useState } from "react";
import { FiRefreshCw } from "react-icons/fi";
import { SettingsHelpModal } from "./PhoneSetupHelp";

// Pinned versions (same as package.json) so a new CDN release can't break the page.
const MEDIAPIPE_BASE = "https://cdn.jsdelivr.net/npm/@mediapipe";
const CAMERA_UTILS_URL = `${MEDIAPIPE_BASE}/camera_utils@0.3.1675466862/camera_utils.js`;
const FACE_MESH_DIR = `${MEDIAPIPE_BASE}/face_mesh@0.4.1633559619`;

// ---- Tuning ----
const TOTAL_TIME_MS = 20000;     // whole check must finish within this
const CALIBRATION_FRAMES = 12;   // frames of a steady, straight face before starting
const HOLD_FRAMES = 4;           // the turn must be held this many frames in a row
const MIN_FACE_WIDTH = 0.28;     // face must fill at least this part of the frame width
const TURN_RATIO = 2.0;          // about 25 degrees, so the server's 20-degree check passes
const ALMOST_RATIO = 1.3;        // started turning: tell the student to turn more

const CHALLENGE_TEXT = {
    TURN_LEFT: "Turn your head LEFT",
    TURN_RIGHT: "Turn your head RIGHT",
};

// One move only: turn the head to a random side. The server measures the real
// head angle in the two photos, which a flat photo or screen can't fake.
const makeChallenges = () => [Math.random() < 0.5 ? "TURN_LEFT" : "TURN_RIGHT"];

const median = (values) => {
    const s = [...values].sort((a, b) => a - b);
    return s[Math.floor(s.length / 2)];
};

const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

function measure(landmarks) {
    const nose = landmarks[1];
    const leftCheek = landmarks[234];
    const rightCheek = landmarks[454];

    const faceWidth = dist(leftCheek, rightCheek);
    const yaw = (nose.x - leftCheek.x) / Math.max(rightCheek.x - nose.x, 1e-6);

    return { faceWidth, yaw };
}

/**
 * Live check: the student turns their head to a random side. Photos are captured automatically:
 * - frontImage: straight face, at the start
 * - turnImage: during the head-turn move
 * onChallengeSuccess({ frontImage, turnImage, turn }) is called when the turn is done.
 */
export default function FacialChallenge({ onChallengeSuccess }) {
    const videoRef = useRef(null);
    const canvasRef = useRef(null);
    const cameraRef = useRef(null);
    const faceMeshRef = useRef(null);
    const runRef = useRef(null); // all per-attempt state, read inside the frame callback

    const [status, setStatus] = useState("Starting camera...");
    const [steps, setSteps] = useState([]);
    const [stepIndex, setStepIndex] = useState(-1);
    const [phase, setPhase] = useState("LOADING"); // LOADING | CALIBRATING | CHALLENGE | DONE | FAILED
    const [cameraBlocked, setCameraBlocked] = useState(false);

    const newAttempt = () => {
        const challenges = makeChallenges();
        runRef.current = {
            challenges,
            index: -1,               // -1 = calibrating
            startedAt: null,
            calib: [],
            base: null,
            hold: 0,
            frontImage: null,
            turnImage: null,
            finished: false,
        };
        setSteps(challenges);
        setStepIndex(-1);
        setPhase("CALIBRATING");
        setStatus("Look straight at the camera and keep still");
    };

    const capture = () => canvasRef.current?.toDataURL("image/jpeg", 0.9) || null;

    const fail = (message) => {
        const run = runRef.current;
        if (!run || run.finished) return;
        run.finished = true;
        setPhase("FAILED");
        setStatus(message);
    };

    const onFrame = (results) => {
        const canvas = canvasRef.current;
        const video = videoRef.current;
        if (canvas && video) {
            canvas.width = video.videoWidth;
            canvas.height = video.videoHeight;
            canvas.getContext("2d").drawImage(results.image, 0, 0, canvas.width, canvas.height);
        }

        const run = runRef.current;
        if (!run || run.finished) return;

        const faces = results.multiFaceLandmarks || [];
        if (faces.length === 0) {
            run.hold = 0;
            setStatus("Face not detected. Look at the camera.");
            return;
        }
        if (faces.length > 1) {
            run.hold = 0;
            setStatus("Only ONE face should be in view.");
            return;
        }

        const m = measure(faces[0]);
        if (m.faceWidth < MIN_FACE_WIDTH) {
            run.hold = 0;
            setStatus("Move closer to the camera.");
            return;
        }

        if (run.startedAt === null) run.startedAt = Date.now();
        if (Date.now() - run.startedAt > TOTAL_TIME_MS) {
            fail("Time is up. Tap Try Again and turn your head when asked.");
            return;
        }

        // ---- Calibration: learn this student's straight face ----
        if (run.index === -1) {
            const roughlyStraight = m.yaw > 0.6 && m.yaw < 1.6;
            if (!roughlyStraight) {
                run.calib = [];
                setStatus("Look straight at the camera and keep still");
                return;
            }
            run.calib.push(m);
            if (run.calib.length < CALIBRATION_FRAMES) return;

            const yaws = run.calib.map((c) => c.yaw);
            // A shaking photo or moving phone is not steady
            if (Math.max(...yaws) / Math.min(...yaws) > 1.35) {
                run.calib = [];
                setStatus("Keep still for a moment...");
                return;
            }

            run.base = { yaw: median(yaws) };
            run.frontImage = capture();
            run.index = 0;
            setPhase("CHALLENGE");
            setStepIndex(0);
            setStatus(CHALLENGE_TEXT[run.challenges[0]]);
            return;
        }

        // ---- Head turn ----
        const challenge = run.challenges[run.index];
        const yawRel = m.yaw / run.base.yaw;
        const toward = challenge === "TURN_LEFT" ? yawRel : 1 / yawRel; // > 1 = turning the right way

        if (toward >= TURN_RATIO) {
            run.hold += 1;
            setStatus("Hold it...");
        } else {
            run.hold = 0;
            setStatus(toward >= ALMOST_RATIO ? "Turn a little more..." : CHALLENGE_TEXT[challenge]);
        }
        if (run.hold < HOLD_FRAMES) return;

        run.turnImage = capture();
        run.finished = true;
        setPhase("DONE");
        setStepIndex(1);
        setStatus("Liveness Verified!");
        if (cameraRef.current) cameraRef.current.stop();
        setTimeout(() => {
            onChallengeSuccess({
                frontImage: run.frontImage,
                turnImage: run.turnImage,
                turn: challenge,
            });
        }, 600);
    };

    // Keep the latest handler without re-creating MediaPipe
    const onFrameRef = useRef(onFrame);
    useEffect(() => {
        onFrameRef.current = onFrame;
    });

    const startCamera = async () => {
        if (!cameraRef.current) return;
        try {
            await cameraRef.current.start();
            setCameraBlocked(false);
        } catch (error) {
            console.error("Camera start failed:", error);
            setStatus("Camera access is blocked.");
            setCameraBlocked(true);
        }
    };

    const retry = async () => {
        newAttempt();
        await startCamera();
    };

    useEffect(() => {
        let cancelled = false;

        const loadScript = (src) =>
            new Promise((resolve, reject) => {
                if (document.querySelector(`script[src="${src}"]`)) {
                    resolve();
                    return;
                }
                const script = document.createElement("script");
                script.src = src;
                script.crossOrigin = "anonymous";
                script.onload = () => resolve();
                script.onerror = () => reject(new Error(`Failed to load ${src}`));
                document.body.appendChild(script);
            });

        const init = async () => {
            try {
                await loadScript(CAMERA_UTILS_URL);
                await loadScript(`${FACE_MESH_DIR}/face_mesh.js`);
                if (cancelled) return;

                const faceMesh = new window.FaceMesh({
                    locateFile: (file) => `${FACE_MESH_DIR}/${file}`,
                });
                faceMesh.setOptions({
                    maxNumFaces: 2,
                    refineLandmarks: true,
                    minDetectionConfidence: 0.5,
                    minTrackingConfidence: 0.5,
                });
                faceMesh.onResults((results) => onFrameRef.current(results));
                faceMeshRef.current = faceMesh;

                cameraRef.current = new window.Camera(videoRef.current, {
                    onFrame: async () => {
                        if (videoRef.current && faceMeshRef.current) {
                            await faceMeshRef.current.send({ image: videoRef.current });
                        }
                    },
                    width: 640,
                    height: 480,
                });

                newAttempt();
                await startCamera();
            } catch (error) {
                console.error("Failed to load MediaPipe:", error);
                setStatus("Failed to load the face check. Check your internet and refresh the page.");
                setPhase("FAILED");
            }
        };

        init();

        return () => {
            cancelled = true;
            if (cameraRef.current) cameraRef.current.stop();
            if (faceMeshRef.current) faceMeshRef.current.close();
        };
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const statusColor =
        phase === "DONE" ? "bg-green-100 text-green-800"
            : phase === "FAILED" ? "bg-red-100 text-red-800"
                : "bg-blue-100 text-blue-800";

    return (
        <div className="flex flex-col items-center">
            {cameraBlocked && (
                <SettingsHelpModal
                    type="camera_denied"
                    onRetry={startCamera}
                    onClose={() => setCameraBlocked(false)}
                />
            )}

            <h2 className="text-2xl font-bold mb-2">Live Verification</h2>

            {steps.length > 0 && (
                <div className="flex gap-2 mb-3 flex-wrap justify-center">
                    {steps.map((step, i) => (
                        <span
                            key={step}
                            className={`px-3 py-1 rounded-full text-sm font-semibold ${
                                i < stepIndex || phase === "DONE"
                                    ? "bg-green-100 text-green-800"
                                    : i === stepIndex
                                        ? "bg-blue-600 text-white"
                                        : "bg-gray-100 text-gray-500"
                            }`}
                        >
                            {CHALLENGE_TEXT[step].replace("your ", "")}
                        </span>
                    ))}
                </div>
            )}

            <div className={`p-4 rounded-xl font-bold mb-4 text-center w-full text-lg shadow-sm transition-colors duration-300 ${statusColor}`}>
                {status}
            </div>

            <div className="relative rounded-2xl overflow-hidden shadow-xl border-4 border-white bg-black w-full max-w-md aspect-[4/3] flex items-center justify-center">
                {/* The video stays in the layout (not display:none) so all phones keep sending frames */}
                <video
                    ref={videoRef}
                    className="absolute inset-0 w-full h-full opacity-0 pointer-events-none"
                    playsInline
                    muted
                    autoPlay
                />
                <canvas
                    ref={canvasRef}
                    className="relative w-full h-full object-cover"
                    style={{ transform: "scaleX(-1)" }}
                />
                {phase === "CALIBRATING" && (
                    <div className="absolute inset-0 pointer-events-none flex justify-center items-center">
                        <div className="w-48 h-64 border-4 border-dashed border-white rounded-[50%] opacity-60" />
                    </div>
                )}
            </div>

            {phase === "FAILED" ? (
                <button
                    onClick={retry}
                    className="mt-6 bg-blue-600 text-white font-bold py-3 px-8 rounded-xl shadow-lg hover:bg-blue-700 transition flex items-center gap-2"
                >
                    <FiRefreshCw className="w-5 h-5" /> Try Again
                </button>
            ) : (
                <p className="text-gray-500 mt-4 text-sm text-center">
                    {phase === "DONE"
                        ? "Completing verification..."
                        : "Look straight first, then turn your head. Photos are taken automatically."}
                </p>
            )}
        </div>
    );
}
