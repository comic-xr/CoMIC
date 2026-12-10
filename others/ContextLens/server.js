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

// ============================================================
// JSON REQUEST SUPPORT
// ============================================================

/*
 * Unity sends JSON requests to:
 *
 * POST /retrieve-knowledge
 * POST /ai-baseline
 *
 * Image uploads to /scan still use multipart/form-data.
 */
app.use(
    express.json({
        limit: "2mb"
    })
);

// ============================================================
// UPLOAD STORAGE
// ============================================================

const uploadsDir =
    path.join(
        __dirname,
        "uploads"
    );

if (!fs.existsSync(uploadsDir)) {
    fs.mkdirSync(uploadsDir);
}

const storage =
    multer.diskStorage({
        destination: (
            req,
            file,
            cb
        ) => {
            cb(
                null,
                uploadsDir
            );
        },

        filename: (
            req,
            file,
            cb
        ) => {
            const uniqueName =
                Date.now() +
                "-" +
                file.originalname;

            cb(
                null,
                uniqueName
            );
        }
    });

const upload =
    multer({
        storage: storage,

        limits: {
            fileSize:
                10 *
                1024 *
                1024
        }
    });

// ============================================================
// CONTEXTLENS KNOWLEDGE BASE
// ============================================================

const knowledgeBasePath =
    path.join(
        __dirname,
        "knowledge-base.json"
    );

let knowledgeBase = {
    version: "",
    description: "",
    entries: []
};

/*
 * Load the retrieval corpus when the backend starts.
 *
 * This keeps the retrieval layer separate from the
 * troubleshooting controller.
 *
 * The backend retrieves relevant knowledge.
 * Unity/controller decides what is eligible and what happens next.
 */
function loadKnowledgeBase() {

    try {

        if (
            !fs.existsSync(
                knowledgeBasePath
            )
        ) {
            console.warn(
                "ContextLens Retrieval: knowledge-base.json was not found."
            );

            knowledgeBase = {
                version: "",
                description: "",
                entries: []
            };

            return;
        }

        const rawKnowledge =
            fs.readFileSync(
                knowledgeBasePath,
                "utf8"
            );

        const parsedKnowledge =
            JSON.parse(
                rawKnowledge
            );

        knowledgeBase = {
            version:
                parsedKnowledge.version ||
                "",

            description:
                parsedKnowledge.description ||
                "",

            entries:
                Array.isArray(
                    parsedKnowledge.entries
                )
                    ? parsedKnowledge.entries
                    : []
        };

        console.log(
            "=========================================="
        );

        console.log(
            "CONTEXTLENS KNOWLEDGE BASE LOADED"
        );

        console.log(
            "Version:",
            knowledgeBase.version
        );

        console.log(
            "Entries:",
            knowledgeBase.entries.length
        );

        console.log(
            "=========================================="
        );
    }
    catch (error) {

        console.error(
            "ContextLens Retrieval: Could not load knowledge-base.json."
        );

        console.error(
            error
        );

        knowledgeBase = {
            version: "",
            description: "",
            entries: []
        };
    }
}

loadKnowledgeBase();

// ============================================================
// RETRIEVAL HELPERS
// ============================================================

function normalizeText(value) {

    if (
        value === undefined ||
        value === null
    ) {
        return "";
    }

    return String(value)
        .toLowerCase()
        .replace(
            /[^a-z0-9+.\- ]/g,
            " "
        )
        .replace(
            /\s+/g,
            " "
        )
        .trim();
}

function flattenToSearchText(value) {

    if (
        value === undefined ||
        value === null
    ) {
        return "";
    }

    if (Array.isArray(value)) {

        return value
            .map(
                item =>
                    flattenToSearchText(
                        item
                    )
            )
            .join(" ");
    }

    if (
        typeof value ===
        "object"
    ) {

        return Object.values(value)
            .map(
                item =>
                    flattenToSearchText(
                        item
                    )
            )
            .join(" ");
    }

    return String(value);
}

function textContainsKeyword(
    normalizedText,
    keyword
) {

    const normalizedKeyword =
        normalizeText(
            keyword
        );

    if (
        !normalizedText ||
        !normalizedKeyword
    ) {
        return false;
    }

    return normalizedText.includes(
        normalizedKeyword
    );
}

function findMatches(
    normalizedText,
    keywords
) {

    const matchedTerms = [];

    if (
        !Array.isArray(
            keywords
        )
    ) {
        return matchedTerms;
    }

    for (
        const keyword
        of keywords
    ) {

        if (
            textContainsKeyword(
                normalizedText,
                keyword
            )
        ) {
            matchedTerms.push(
                keyword
            );
        }
    }

    return matchedTerms;
}

function scoreKnowledgeEntry(
    entry,
    requestContext
) {

    const deviceText =
        requestContext.deviceText;

    const problemText =
        requestContext.problemText;

    const evidenceText =
        requestContext.evidenceText;

    const allText =
        requestContext.allText;

    const deviceMatches =
        findMatches(
            deviceText,
            entry.deviceKeywords
        );

    const problemMatches =
        findMatches(
            problemText,
            entry.problemKeywords
        );

    const evidenceMatches =
        findMatches(
            evidenceText,
            entry.evidenceKeywords
        );

    const generalDeviceMatches =
        findMatches(
            allText,
            entry.deviceKeywords
        );

    const generalProblemMatches =
        findMatches(
            allText,
            entry.problemKeywords
        );

    const generalEvidenceMatches =
        findMatches(
            allText,
            entry.evidenceKeywords
        );

    let score = 0;

    /*
     * Strong direct matches.
     */
    score +=
        deviceMatches.length *
        6;

    score +=
        problemMatches.length *
        4;

    score +=
        evidenceMatches.length *
        3;

    /*
     * Smaller fallback contribution.
     */
    score +=
        generalDeviceMatches.length *
        1;

    score +=
        generalProblemMatches.length *
        1;

    score +=
        generalEvidenceMatches.length *
        1;

    /*
     * Device-family phrase match.
     */
    const normalizedFamily =
        normalizeText(
            entry.deviceFamily
        );

    if (
        normalizedFamily &&
        allText.includes(
            normalizedFamily
        )
    ) {
        score += 8;
    }

    const matchedTerms =
        Array.from(
            new Set([
                ...deviceMatches,
                ...problemMatches,
                ...evidenceMatches,
                ...generalDeviceMatches,
                ...generalProblemMatches,
                ...generalEvidenceMatches
            ])
        );

    return {
        score:
            score,

        matchedTerms:
            matchedTerms,

        deviceMatches:
            deviceMatches,

        problemMatches:
            problemMatches,

        evidenceMatches:
            evidenceMatches
    };
}

function buildRetrievedKnowledgeEntry(
    entry,
    retrievalInfo
) {

    return {
        id:
            entry.id ||
            "",

        deviceFamily:
            entry.deviceFamily ||
            "",

        conditionId:
            entry.conditionId ||
            "",

        conditionDisplayName:
            entry.conditionDisplayName ||
            "",

        checkId:
            entry.checkId ||
            "",

        stepType:
            entry.stepType ||
            "",

        displayName:
            entry.displayName ||
            "",

        purpose:
            entry.purpose ||
            "",

        instruction:
            entry.instruction ||
            "",

        expectedEvidence:
            entry.expectedEvidence ||
            "",

        estimatedEffortSeconds:
            Number(
                entry.estimatedEffortSeconds ??
                0
            ),

        utility:
            Number(
                entry.utility ??
                0
            ),

        prerequisites:
            Array.isArray(
                entry.prerequisites
            )
                ? entry.prerequisites
                : [],

        sourceTitle:
            entry.sourceTitle ||
            "",

        sourceType:
            entry.sourceType ||
            "",

        sourceSection:
            entry.sourceSection ||
            "",

        sourceUrl:
            entry.sourceUrl ||
            "",

        retrievalScore:
            retrievalInfo.score,

        matchedTerms:
            retrievalInfo.matchedTerms
    };
}

// ============================================================
// HEALTH
// ============================================================

app.get(
    "/health",
    (
        req,
        res
    ) => {

        res.json({
            status:
                "ok",

            message:
                "ContextLens backend is running",

            retrievalKnowledgeEntries:
                knowledgeBase.entries.length,

            knowledgeBaseVersion:
                knowledgeBase.version
        });
    }
);

// ============================================================
// KNOWLEDGE RETRIEVAL ENDPOINT
// ============================================================

app.post(
    "/retrieve-knowledge",
    (
        req,
        res
    ) => {

        const requestId =
            crypto.randomUUID();

        try {

            const request =
                req.body ||
                {};

            const deviceId =
                request.deviceId ||
                "";

            const deviceModel =
                request.deviceModel ||
                request.objectName ||
                "";

            const category =
                request.category ||
                "";

            const userProblem =
                request.userProblem ||
                request.activeTask ||
                request.problem ||
                "";

            const evidence =
                request.evidence ||
                request.description ||
                request.currentEvidence ||
                "";

            let topK =
                Number(
                    request.topK ??
                    8
                );

            if (
                !Number.isFinite(
                    topK
                )
            ) {
                topK = 8;
            }

            topK =
                Math.max(
                    1,
                    Math.min(
                        topK,
                        20
                    )
                );

            if (
                !deviceModel &&
                !deviceId &&
                !userProblem &&
                !evidence
            ) {

                return res
                    .status(400)
                    .json({
                        success:
                            false,

                        requestId:
                            requestId,

                        query:
                            {},

                        retrievedCount:
                            0,

                        results:
                            [],

                        errorMessage:
                            "Retrieval requires a device, problem, or evidence description."
                    });
            }

            if (
                !Array.isArray(
                    knowledgeBase.entries
                ) ||
                knowledgeBase.entries.length ===
                    0
            ) {

                return res
                    .status(500)
                    .json({
                        success:
                            false,

                        requestId:
                            requestId,

                        query:
                            {},

                        retrievedCount:
                            0,

                        results:
                            [],

                        errorMessage:
                            "ContextLens knowledge base is empty or unavailable."
                    });
            }

            const deviceText =
                normalizeText(
                    [
                        deviceId,
                        deviceModel,
                        category
                    ].join(" ")
                );

            const problemText =
                normalizeText(
                    userProblem
                );

            const evidenceText =
                normalizeText(
                    flattenToSearchText(
                        evidence
                    )
                );

            const allText =
                normalizeText(
                    [
                        deviceId,
                        deviceModel,
                        category,
                        userProblem,
                        flattenToSearchText(
                            evidence
                        )
                    ].join(" ")
                );

            const requestContext = {
                deviceText:
                    deviceText,

                problemText:
                    problemText,

                evidenceText:
                    evidenceText,

                allText:
                    allText
            };

            const scoredEntries =
                knowledgeBase.entries
                    .map(
                        entry => {

                            const retrievalInfo =
                                scoreKnowledgeEntry(
                                    entry,
                                    requestContext
                                );

                            return {
                                entry:
                                    entry,

                                retrievalInfo:
                                    retrievalInfo
                            };
                        }
                    )

                    /*
                     * IMPORTANT:
                     *
                     * A minimum score of 10 prevents weak accidental
                     * keyword matches from unrelated device families.
                     *
                     * Example:
                     * the word "display" from an AV receiver should
                     * not cause monitor troubleshooting entries to
                     * appear unless there is stronger supporting context.
                     */
                    .filter(
                        item =>
                            item
                                .retrievalInfo
                                .score >=
                            10
                    )

                    .sort(
                        (
                            a,
                            b
                        ) =>
                            b
                                .retrievalInfo
                                .score -
                            a
                                .retrievalInfo
                                .score
                    )

                    .slice(
                        0,
                        topK
                    );

            const results =
                scoredEntries.map(
                    item =>
                        buildRetrievedKnowledgeEntry(
                            item.entry,
                            item.retrievalInfo
                        )
                );

            console.log(
                "\n=========================================="
            );

            console.log(
                "CONTEXTLENS KNOWLEDGE RETRIEVAL"
            );

            console.log(
                "Request ID:",
                requestId
            );

            console.log(
                "Device:",
                deviceModel ||
                deviceId
            );

            console.log(
                "Problem:",
                userProblem
            );

            console.log(
                "Evidence:",
                flattenToSearchText(
                    evidence
                )
            );

            console.log(
                "Retrieved entries:",
                results.length
            );

            for (
                const result
                of results
            ) {

                console.log(
                    result.checkId +
                    " | score=" +
                    result.retrievalScore +
                    " | matched=" +
                    result.matchedTerms.join(
                        ", "
                    )
                );
            }

            console.log(
                "==========================================\n"
            );

            return res.json({
                success:
                    true,

                requestId:
                    requestId,

                knowledgeBaseVersion:
                    knowledgeBase.version,

                query: {
                    deviceId:
                        deviceId,

                    deviceModel:
                        deviceModel,

                    category:
                        category,

                    userProblem:
                        userProblem,

                    evidence:
                        evidence,

                    topK:
                        topK
                },

                retrievedCount:
                    results.length,

                results:
                    results,

                errorMessage:
                    ""
            });
        }
        catch (error) {

            console.error(
                "ContextLens retrieval error:"
            );

            console.error(
                error
            );

            return res
                .status(500)
                .json({
                    success:
                        false,

                    requestId:
                        requestId,

                    query:
                        {},

                    retrievedCount:
                        0,

                    results:
                        [],

                    errorMessage:
                        "ContextLens knowledge retrieval failed."
                });
        }
    }
);

// ============================================================
// IMAGE SCAN ENDPOINT
// ============================================================

app.post(
    "/scan",
    upload.single("image"),
    async (
        req,
        res
    ) => {

        if (!req.file) {

            return res
                .status(400)
                .json({
                    status:
                        "error",

                    message:
                        "No image was uploaded"
                });
        }

        try {

            console.log(
                "ContextLens received image:"
            );

            console.log(
                req.file.path
            );

            const imageBuffer =
                fs.readFileSync(
                    req.file.path
                );

            const base64Image =
                imageBuffer.toString(
                    "base64"
                );

            console.log(
                "ContextLens: Sending image to AI..."
            );

            const response =
                await openai
                    .responses
                    .create({
                        model:
                            "gpt-5.6-luna",

                        input: [
                            {
                                role:
                                    "user",

                                content: [
                                    {
                                        type:
                                            "input_text",

                                        text:
`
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
                                        type:
                                            "input_image",

                                        image_url:
                                            `data:image/jpeg;base64,${base64Image}`,

                                        detail:
                                            "high"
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

            return res.json({
                status:
                    "success",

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

            console.error(
                error
            );

            return res
                .status(500)
                .json({
                    status:
                        "error",

                    message:
                        "AI analysis failed"
                });
        }
    }
);

// ============================================================
// CONDITION A — EQUALLY INFORMED AI BASELINE
// ============================================================

app.post(
    "/ai-baseline",
    async (
        req,
        res
    ) => {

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

            if (
                !baselineRequest ||
                !baselineRequest.deviceId ||
                !baselineRequest.activeTask ||
                !baselineRequest.currentGoal
            ) {

                return res
                    .status(400)
                    .json({
                        selectedCheckId:
                            "",

                        selectedDisplayName:
                            "",

                        reasoning:
                            "",

                        userFacingInstruction:
                            "",

                        contextVersion:
                            baselineRequest
                                ?.contextVersion ??
                            0,

                        requestId:
                            requestId,

                        success:
                            false,

                        errorMessage:
                            "AI baseline request is missing required troubleshooting fields."
                    });
            }

            const eligibleCandidates =
                Array.isArray(
                    baselineRequest
                        .eligibleCandidates
                )
                    ? baselineRequest
                        .eligibleCandidates
                    : [];

            if (
                eligibleCandidates.length ===
                0
            ) {

                return res
                    .status(400)
                    .json({
                        selectedCheckId:
                            "",

                        selectedDisplayName:
                            "",

                        reasoning:
                            "",

                        userFacingInstruction:
                            "",

                        contextVersion:
                            baselineRequest
                                .contextVersion ??
                            0,

                        requestId:
                            requestId,

                        success:
                            false,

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

            const prompt =
`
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
                await openai
                    .responses
                    .create({
                        model:
                            "gpt-6-luna",

                        input: [
                            {
                                role:
                                    "user",

                                content:
                                    prompt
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

                return res
                    .status(500)
                    .json({
                        selectedCheckId:
                            "",

                        selectedDisplayName:
                            "",

                        reasoning:
                            "",

                        userFacingInstruction:
                            "",

                        contextVersion:
                            baselineRequest
                                .contextVersion,

                        requestId:
                            requestId,

                        success:
                            false,

                        errorMessage:
                            "AI baseline returned invalid JSON."
                    });
            }

            if (
                !allowedCheckIds.includes(
                    aiDecision
                        .selectedCheckId
                )
            ) {

                console.error(
                    "Condition A selected an invalid candidate:",
                    aiDecision.selectedCheckId
                );

                return res
                    .status(500)
                    .json({
                        selectedCheckId:
                            "",

                        selectedDisplayName:
                            "",

                        reasoning:
                            aiDecision
                                .reasoning ||
                            "",

                        userFacingInstruction:
                            aiDecision
                                .userFacingInstruction ||
                            "",

                        contextVersion:
                            baselineRequest
                                .contextVersion,

                        requestId:
                            requestId,

                        success:
                            false,

                        errorMessage:
                            "AI selected a check that was not in the eligible candidate list."
                    });
            }

            const selectedCandidate =
                eligibleCandidates.find(
                    candidate =>
                        candidate.checkId ===
                        aiDecision
                            .selectedCheckId
                );

            const finalResponse = {

                selectedCheckId:
                    aiDecision
                        .selectedCheckId,

                selectedDisplayName:
                    selectedCandidate
                        ?.displayName ||
                    "",

                reasoning:
                    aiDecision
                        .reasoning ||
                    "",

                userFacingInstruction:
                    aiDecision
                        .userFacingInstruction ||
                    "",

                contextVersion:
                    baselineRequest
                        .contextVersion,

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

            console.error(
                error
            );

            return res
                .status(500)
                .json({
                    selectedCheckId:
                        "",

                    selectedDisplayName:
                        "",

                    reasoning:
                        "",

                    userFacingInstruction:
                        "",

                    contextVersion:
                        req.body
                            ?.contextVersion ??
                        0,

                    requestId:
                        requestId,

                    success:
                        false,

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
            "POST /retrieve-knowledge"
        );

        console.log(
            "POST /scan"
        );

        console.log(
            "POST /ai-baseline"
        );
    }
);
