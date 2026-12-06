import * as faceapi from "@vladmandic/face-api";

const MODEL_URL = "https://cdn.jsdelivr.net/npm/@vladmandic/face-api/model/";

let modelsPromise = null;

// Load the face models once; every caller awaits the same promise,
// so a slow mobile connection waits instead of failing.
export const loadFaceModels = () => {
    if (!modelsPromise) {
        modelsPromise = Promise.all([
            faceapi.nets.ssdMobilenetv1.loadFromUri(MODEL_URL),
            faceapi.nets.faceLandmark68Net.loadFromUri(MODEL_URL),
            faceapi.nets.faceRecognitionNet.loadFromUri(MODEL_URL),
        ]).catch((error) => {
            modelsPromise = null; // allow a retry later
            throw error;
        });
    }
    return modelsPromise;
};

const detectOnce = (img, minConfidence) =>
    faceapi
        .detectSingleFace(img, new faceapi.SsdMobilenetv1Options({ minConfidence }))
        .withFaceLandmarks()
        .withFaceDescriptor();

const tryDetect = async (img) => {
    for (const minConfidence of [0.5, 0.3]) {
        const detection = await detectOnce(img, minConfidence);
        if (detection) return detection;
    }
    return null;
};

/**
 * Find one face and its descriptor in an <img>.
 * Some phones' graphics (WebGL) fail inside face-api; if that happens we
 * switch to the slower CPU engine, which works everywhere, and try again.
 * Returns { detection, error } where error is the last error message, if any.
 */
export const detectFaceRobust = async (img) => {
    await loadFaceModels();
    await faceapi.tf.ready();

    let lastError = null;

    try {
        const detection = await tryDetect(img);
        if (detection) return { detection, error: null };
    } catch (error) {
        console.error(`Face detection failed on ${faceapi.tf.getBackend()}:`, error);
        lastError = error;
    }

    if (faceapi.tf.getBackend() !== "cpu") {
        try {
            await faceapi.tf.setBackend("cpu");
            await faceapi.tf.ready();
            const detection = await tryDetect(img);
            if (detection) return { detection, error: null };
        } catch (error) {
            console.error("Face detection failed on cpu:", error);
            lastError = error;
        }
    }

    return {
        detection: null,
        error: lastError ? lastError.message || String(lastError) : null,
    };
};

export const loadImage = (src, { crossOrigin = false } = {}) =>
    new Promise((resolve, reject) => {
        const img = document.createElement("img");
        if (crossOrigin) img.crossOrigin = "anonymous";
        img.onload = () => resolve(img);
        img.onerror = () => reject(new Error("Could not load the image"));
        img.src = src;
    });

export { faceapi };
