const express = require("express");
const multer = require("multer");
require("dotenv").config();
const OpenAI = require("openai");
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");

const openai = new OpenAI({
    apiKey: process.env.OPENAI_API_KEY
});

const app = express();
const PORT = 3000;

/*
 * Allow Unity to send JSON requests to the
 * Condition A AI baseline endpoint.
 *
 * This does not interfere with the multipart/form-data
 * image uploads used by /scan.
 */
app.use(
    express.json({
        limit: "2mb"
    })
);

// Create uploads folder automatically if it does not exist
const uploadsDir = path.join(__dirname, "uploads");

if (!fs.existsSync(uploadsDir)) {
    fs.mkdirSync(uploadsDir);
}

// Configure how uploaded images are stored
const storage = multer.diskStorage({
    destination: (req, file, cb) => {
        cb(null, uploadsDir);
    },

    filename: (req, file, cb) => {
        const uniqueName =
            Date.now() + "-" + file.originalname;

        cb(null, uniqueName);
    }
});

const upload = multer({
    storage: storage,
    limits: {
        fileSize: 10 * 1024 * 1024
    }
});

// ============================================================
// HEALTH
// ============================================================

app.get("/health", (req, res) => {
    res.json({
        status: "ok",
        message: "ContextLens backend is running"
    });
});

// ============================================================
// IMAGE SCAN ENDPOINT
// ============================================================

app.post(
    "/scan",
    upload.single("image"),
    async (req, res) => {

        if (!req.file) {
            return res.status(400).json({
                status: "error",
                message: "No image was uploaded"
            });
        }

        try {
            console.log("ContextLens received image:");
            console.log(req.file.path);

            // Read the uploaded JPEG
            const imageBuffer =
                fs.readFileSync(req.file.path);

            const base64Image =
                imageBuffer.toString("base64");

            console.log(
                "ContextLens: Sending image to AI..."
            );

            const response =
                await openai.responses.create({
                    model: "gpt-5.6-luna",

                    input: [
                        {
                            role: "user",

                            content: [
                                {
                                    type: "input_text",

                                    text: `
You are the visual evidence component of ContextLens,
a mobile AR assistant for consumer technology troubleshooting.

Analyze the image and identify the primary consumer technology
device visible.

IMPORTANT AV RECEIVER / HOME THEATER RULE:

If the primary device is an AV receiver, home-theater receiver,
audio receiver, or surround-sound receiver, carefully inspect the
ILLUMINATED FRONT-PANEL DISPLAY.

Try to identify TWO separate pieces of evidence:

1. INCOMING AUDIO FORMAT

Examples include:
Dolby Digital+
Dolby Digital
DTS
PCM
2.0
5.1
7.1
Multichannel

2. LISTENING / DECODING MODE

Examples include:
Stereo
Digital Stereo
Dolby Surround
Dolby Atmos
DTS Neural:X
DTS Neo
Multichannel
Surround

IMPORTANT:

The incoming audio format and listening mode are NOT necessarily
the same thing.

For example:

Incoming audio format may be Dolby Digital,
while the receiver may still be operating in a Stereo listening mode.

Do NOT infer either value from the receiver brand, model,
input name, buttons, expected capabilities, or normal behavior.

Only report evidence that is actually visible on the receiver display.

Carefully inspect all illuminated text on the front panel.

If the display shows an incoming signal format such as
Dolby Digital, Dolby Digital+, DTS, PCM, 5.1, or 7.1,
report it as the audio format.

If the display separately shows a listening or decoding mode such as
Stereo, Digital Stereo, Dolby Surround, Dolby Atmos,
DTS Neural:X, DTS Neo, Multichannel, or Surround,
report it as the listening mode.

If only one of the two values can be read confidently,
return UNKNOWN for the other value.

For an AV receiver, the description MUST use exactly this general form:

"AV receiver front display. Audio format: <value or UNKNOWN>. Listening mode: <value or UNKNOWN>."

Examples:

"AV receiver front display. Audio format: Dolby Digital. Listening mode: Stereo."

"AV receiver front display. Audio format: Dolby Digital+. Listening mode: Dolby Surround."

"AV receiver front display. Audio format: Dolby Digital. Listening mode: UNKNOWN."

"AV receiver front display. Audio format: UNKNOWN. Listening mode: Digital Stereo."

If neither value can be confidently read, use:

"AV receiver front display. Audio format: UNKNOWN. Listening mode: UNKNOWN."

Do not guess.

For other consumer technology devices, give one short sentence
describing the device.

Return ONLY valid JSON using exactly this structure:

{
  "objectName": "device name",
  "category": "device category",
  "description": "one short sentence describing the device or receiver display evidence"
}

If you cannot confidently identify a technology device, use:

{
  "objectName": "Unknown Device",
  "category": "Unknown",
  "description": "The device could not be identified clearly."
}
`
                                },

                                {
                                    type: "input_image",

                                    image_url:
                                        `data:image/jpeg;base64,${base64Image}`,

                                    detail: "high"
                                }
                            ]
                        }
                    ]
                });

            console.log(
                "ContextLens AI response:"
            );

            console.log(
                response.output_text
            );

            let analysis;

            try {
                analysis =
                    JSON.parse(
                        response.output_text
                    );
            }
            catch {
                analysis = {
                    rawResponse:
                        response.output_text
                };
            }

            res.json({
                status: "success",
                message:
                    "Image analyzed successfully",
                filename:
                    req.file.filename,
                analysis:
                    analysis
            });
        }
        catch (error) {

            console.error(
                "ContextLens AI error:"
            );

            console.error(error);

            res.status(500).json({
                status: "error",
                message: "AI analysis failed"
            });
        }
    }
);

// ============================================================
// CONDITION A — EQUALLY INFORMED AI BASELINE
// ============================================================

app.post(
    "/ai-baseline",
    async (req, res) => {

        const requestId =
            crypto.randomUUID();

        try {
            const baselineRequest =
                req.body;

            console.log(
                "\n=========================================="
            );

            console.log(
                "CONTEXTLENS CONDITION A REQUEST"
            );

            console.log(
                "Request ID:",
                requestId
            );

            /*
             * Basic request validation.
             */
            if (
                !baselineRequest ||
                !baselineRequest.deviceId ||
                !baselineRequest.activeTask ||
                !baselineRequest.currentGoal
            ) {
                return res.status(400).json({
                    selectedCheckId: "",
                    selectedDisplayName: "",
                    reasoning: "",
                    userFacingInstruction: "",
                    contextVersion:
                        baselineRequest?.contextVersion ?? 0,
                    requestId: requestId,
                    success: false,
                    errorMessage:
                        "AI baseline request is missing required troubleshooting fields."
                });
            }

            const eligibleCandidates =
                Array.isArray(
                    baselineRequest.eligibleCandidates
                )
                    ? baselineRequest.eligibleCandidates
                    : [];

            if (eligibleCandidates.length === 0) {
                return res.status(400).json({
                    selectedCheckId: "",
                    selectedDisplayName: "",
                    reasoning: "",
                    userFacingInstruction: "",
                    contextVersion:
                        baselineRequest.contextVersion ?? 0,
                    requestId: requestId,
                    success: false,
                    errorMessage:
                        "No eligible troubleshooting candidates were supplied."
                });
            }

            const allowedCheckIds =
                eligibleCandidates.map(
                    candidate =>
                        candidate.checkId
                );

            console.log(
                "Device:",
                baselineRequest.deviceModel
            );

            console.log(
                "Task:",
                baselineRequest.activeTask
            );

            console.log(
                "Context Version:",
                baselineRequest.contextVersion
            );

            console.log(
                "Eligible Candidates:",
                allowedCheckIds
            );

            /*
             * IMPORTANT FOR EXPERIMENT FAIRNESS
             *
             * Condition A receives the same current
             * troubleshooting information made available
             * by Unity.
             *
             * The model is explicitly instructed to use
             * only the supplied information.
             *
             * The adaptive ContextLens usefulness score,
             * effort penalty, and final score are NOT
             * supplied.
             */
            const prompt = `
You are Condition A in a controlled troubleshooting experiment.

You are an equally informed AI troubleshooting baseline.

Your task is to choose the SINGLE best next troubleshooting step
from the eligible candidates supplied below.

IMPORTANT EXPERIMENT RULES:

1. Use ONLY the information contained in the supplied JSON.
2. Do not invent observations.
3. Do not assume an unknown condition is absent.
4. Do not claim the troubleshooting goal is complete unless
   functional verification is one of the supplied eligible choices.
5. You may consider the supplied estimated effort values.
6. You do NOT have access to the ContextLens adaptive usefulness
   score, effort penalty, final score, or selector policy.
7. You MUST select exactly one checkId from eligibleCandidates.
8. Do not return a check that is not currently eligible.
9. Prefer a step that is useful for resolving uncertainty or
   correcting an established fault while considering the supplied
   effort estimate.
10. Return ONLY valid JSON. Do not use Markdown or code fences.

Return exactly this JSON structure:

{
  "selectedCheckId": "one eligible checkId",
  "reasoning": "brief explanation of why this is the best next step",
  "userFacingInstruction": "short instruction that could be shown to the user"
}

CURRENT TROUBLESHOOTING STATE:

${JSON.stringify(
    baselineRequest,
    null,
    2
)}
`;

            console.log(
                "ContextLens: Sending Condition A request to AI..."
            );

            const aiResponse =
                await openai.responses.create({
                    /*
                     * Current efficient Luna model.
                     *
                     * If necessary later, we can put this
                     * in .env so the exact experiment model
                     * is frozen/configurable.
                     */
                    model: "gpt-6-luna",

                    input: [
                        {
                            role: "user",
                            content: prompt
                        }
                    ]
                });

            console.log(
                "Condition A raw AI response:"
            );

            console.log(
                aiResponse.output_text
            );

            let aiDecision;

            try {
                aiDecision =
                    JSON.parse(
                        aiResponse.output_text
                    );
            }
            catch (parseError) {

                console.error(
                    "Condition A returned invalid JSON."
                );

                return res.status(500).json({
                    selectedCheckId: "",
                    selectedDisplayName: "",
                    reasoning: "",
                    userFacingInstruction: "",
                    contextVersion:
                        baselineRequest.contextVersion,
                    requestId: requestId,
                    success: false,
                    errorMessage:
                        "AI baseline returned invalid JSON."
                });
            }

            /*
             * Security / experimental-validity check:
             *
             * The model is not allowed to invent a new
             * troubleshooting action.
             */
            if (
                !allowedCheckIds.includes(
                    aiDecision.selectedCheckId
                )
            ) {
                console.error(
                    "Condition A selected an invalid candidate:",
                    aiDecision.selectedCheckId
                );

                return res.status(500).json({
                    selectedCheckId: "",
                    selectedDisplayName: "",
                    reasoning:
                        aiDecision.reasoning || "",
                    userFacingInstruction:
                        aiDecision.userFacingInstruction || "",
                    contextVersion:
                        baselineRequest.contextVersion,
                    requestId: requestId,
                    success: false,
                    errorMessage:
                        "AI selected a check that was not in the eligible candidate list."
                });
            }

            /*
             * Get the authoritative display name from
             * Unity's supplied candidate instead of
             * allowing the AI to invent one.
             */
            const selectedCandidate =
                eligibleCandidates.find(
                    candidate =>
                        candidate.checkId ===
                        aiDecision.selectedCheckId
                );

            const finalResponse = {
                selectedCheckId:
                    aiDecision.selectedCheckId,

                selectedDisplayName:
                    selectedCandidate?.displayName || "",

                reasoning:
                    aiDecision.reasoning || "",

                userFacingInstruction:
                    aiDecision.userFacingInstruction || "",

                /*
                 * Return exactly the context version that
                 * produced this request.
                 *
                 * Unity will compare this against its
                 * current context and reject stale results.
                 */
                contextVersion:
                    baselineRequest.contextVersion,

                requestId:
                    requestId,

                success:
                    true,

                errorMessage:
                    ""
            };

            console.log(
                "Condition A validated decision:"
            );

            console.log(
                finalResponse
            );

            console.log(
                "==========================================\n"
            );

            return res.json(
                finalResponse
            );
        }
        catch (error) {

            console.error(
                "Condition A AI baseline error:"
            );

            console.error(error);

            return res.status(500).json({
                selectedCheckId: "",
                selectedDisplayName: "",
                reasoning: "",
                userFacingInstruction: "",
                contextVersion:
                    req.body?.contextVersion ?? 0,
                requestId: requestId,
                success: false,
                errorMessage:
                    "Condition A AI baseline request failed."
            });
        }
    }
);

// ============================================================
// START SERVER
// ============================================================

app.listen(
    PORT,
    "0.0.0.0",
    () => {
        console.log(
            `ContextLens backend running on port ${PORT}`
        );

        console.log(
            "Available endpoints:"
        );

        console.log(
            "GET  /health"
        );

        console.log(
            "POST /scan"
        );

        console.log(
            "POST /ai-baseline"
        );
    }
);