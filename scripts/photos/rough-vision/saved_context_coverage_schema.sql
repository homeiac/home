CREATE TABLE IF NOT EXISTS household_video_action_evaluation.saved_context_checks (
    check_id uuid PRIMARY KEY,
    checked_at timestamptz NOT NULL,
    matching_rule text NOT NULL
);

CREATE TABLE IF NOT EXISTS household_video_action_evaluation.saved_context_video_coverage (
    check_id uuid NOT NULL REFERENCES household_video_action_evaluation.saved_context_checks (check_id),
    asset text NOT NULL,
    source_version_sha256 text,
    cricket boolean NOT NULL,
    caption_saved boolean NOT NULL,
    audio_disposition text NOT NULL CHECK (audio_disposition IN (
        'transcript_saved', 'no_speech_or_audio', 'uncertain_speech',
        'speech_missing_text', 'audio_unresolved', 'no_matching_caption_job',
        'unmatchable_source'
    )),
    PRIMARY KEY (check_id, asset)
);
