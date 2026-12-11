const express = require("express");
const router = express.Router();
const Session = require("../models/Session");
const SessionScore = require("../models/SessionScore");

router.get("/", async (req, res) => {
  try {
    // 1. Counts
    const totalScored = await SessionScore.countDocuments();
    const flaggedCount = await SessionScore.countDocuments({
      is_anomaly: true,
    });

    // 2. Ten most anomalous flagged sessions
    const flagged = await SessionScore.find({ is_anomaly: true })
      .sort({ anomaly_score: -1 })
      .limit(10)
      .lean();

    // 3. Attach each session's own summary stats
    const sessions = await Session.find({
      session_id: { $in: flagged.map((f) => f.session_id) },
    }).lean();
    const bySession = Object.fromEntries(
      sessions.map((s) => [s.session_id, s]),
    );

    const topAnomalies = flagged.map((f) => {
      const s = bySession[f.session_id] || {};
      return {
        session_id: f.session_id,
        anomaly_score: Number(f.anomaly_score.toFixed(3)),
        user_id: s.user_id ?? null,
        start_ts: s.start_ts ?? null,
        total_events: s.total_events ?? null,
        avg_confidence:
          s.avg_confidence == null ? null : Number(s.avg_confidence.toFixed(3)),
        success_rate:
          s.success_rate == null
            ? null
            : Number((s.success_rate * 100).toFixed(1)),
        avg_latency: Math.round(s.avg_processing_latency_ms ?? 0),
        retry_count_total: s.retry_count_total ?? 0,
      };
    });

    res.json({
      totalScored,
      flaggedCount,
      flaggedRate: totalScored
        ? Number(((flaggedCount / totalScored) * 100).toFixed(1))
        : 0,
      topAnomalies,
    });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

module.exports = router;