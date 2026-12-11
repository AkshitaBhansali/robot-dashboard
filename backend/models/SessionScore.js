const mongoose = require("mongoose");

// Written by ml/train.py. Collection name is set explicitly so Mongoose
// reads "session_scores" instead of guessing "sessionscores".
const sessionScoreSchema = new mongoose.Schema({
  session_id: { type: String, required: true },
  anomaly_score: { type: Number, required: true }, // higher = more unusual
  is_anomaly: { type: Boolean, required: true },
});

module.exports = mongoose.model(
  "SessionScore",
  sessionScoreSchema,
  "session_scores",
);